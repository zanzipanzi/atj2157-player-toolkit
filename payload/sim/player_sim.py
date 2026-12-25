#!/usr/bin/env python3
"""A simulated player: run the real payload binaries against a model of the chip, without any hardware.

What is real:   the compiled payloads (spiid, spistat, spiread, spiwrite). Their ARM code runs unchanged in the
                Unicorn CPU emulator, and the host scripts call this file as if it were `actions_dump`.
What is a model: the SPI controller, the GD25Q32 flash with its write protection, the scrambler
                (tools/spi_scrambler.py) and the seven ROM functions the payloads call. The model follows
                docs/technical-notes.md. A pass shows that the code does what the notes describe. It does NOT
                prove anything about a real player.

Modelling choices: a flash command starts at the FIFO-reset pulse (CTL bit 3) and takes effect when the next one
starts or the payload returns; erase and program keep WIP set for a few status polls.

usage as a library: see tools/tests/test_payload_sim.py
usage as actions_dump (state is kept in the directory $SIM_DIR):
  player_sim.py new <raw_image> [normal]              create a simulated player with this flash content, in ADFU with
                                                      adfus running, or in the normal USB disk mode
  player_sim.py --id 10d6:1101 adfu_reboot            normal mode -> ADFU
  player_sim.py adfu_info                             print the chip id
  player_sim.py chip 2157 <command> ...               the actions_dump commands the host scripts use:
      simple_switch, write_mem, exec_ret, read_mem2, simple_exec
Faults to rehearse; <command>:3 means only the third time the command is used:
  SIM_FAIL=<command>              lost USB connection: the command fails
  SIM_SILENT=<command>            the command and the ones after it do nothing, but the exit code is 0. The real
                                  actions_dump does this after `unexpected status` or `unexpected response`
  SIM_SHORT=read_mem2:3           the answer is cut in half
  SIM_FLIP=read_mem2:3:12:0x40    bad read: XOR byte 12 with 0x40 (default: the middle byte with 1)
"""
import json
import os
import struct
import sys
from pathlib import Path

try:
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                                   UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_M4)
except ImportError as exc:
    raise ImportError('needs the "unicorn" package: pip install unicorn') from exc

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / 'tools'))
import spi_scrambler  # noqa: E402

FLASH_SIZE = 4 * 1024 * 1024
RAM_BASE, RAM_SIZE = 0x100000, 0x38000
CODE, STACK_TOP = 0x11E000, 0x137F00
SPI_BASE = 0xC00A0000
CTL, STAT, TXD, RXD, LEN = 0x00, 0x04, 0x08, 0x0C, 0x10
CTL_FIFO_RESET, CTL_TX_SCRAMBLE = 0x8, 0x2000
CFG_DESCRAMBLE = 0x100034 + 0x68
WIP, WEL = 0x01, 0x02
BUSY_POLLS = 3
READ_STATUS = {0x05, 0x35, 0x15}
READ_ONLY = READ_STATUS | {0x9F, 0xAB, 0x03, 0x0B}     # commands that change nothing on the flash
ATJ2157 = 0x3051
NORMAL_ID, ADFU_ID = '10d6:1101', '10d6:10d6'
ROM = (b'simulated boot ROM, not the vendor one. ' * 1639)[:0x10000]


class Flash:
    """GD25Q32: only the commands the payloads send, with volatile and non-volatile status registers.

    The real chip was never tested with 0x50 while WEL is set. The model takes the bad case: a status write (0x01)
    with WEL set always changes the non-volatile copy, whether 0x50 was sent or not.
    """

    def __init__(self, image, sr1=0x08, sr2=0x40):
        self.size = len(image)
        if self.size not in {1 << n for n in range(16, 25)}:
            raise ValueError('the flash image must be 64 KiB to 16 MiB, a power of two (4 MiB on the tested player)')
        self.data = bytearray(image)
        self.jedec = b'\xc8\x40' + bytes([self.size.bit_length() - 1])
        self.nonvolatile = [sr1, sr2]
        self.volatile = [sr1, sr2]
        self.wel = self.volatile_enable = False
        self.wel_sticks_after = None                   # fault: after this opcode WEL is set and cannot be cleared
        self.wel_stuck = False
        self.nonvolatile_writes = 0
        self.busy = 0                                  # status polls until the last erase or program is done
        self.busy_polls = {0x20: BUSY_POLLS, 0x02: BUSY_POLLS}
        self.log = []                                  # every opcode that is not READ_ONLY, with its address

    def power_cycle(self):
        self.volatile = list(self.nonvolatile)
        self.wel = self.volatile_enable = False

    def is_protected(self, addr):
        """BP2..BP0 with TB = SEC = 0: the top 64 KiB << (BP - 1). CMP inverts the choice."""
        bp = self.volatile[0] >> 2 & 7
        size = min(0x10000 << (bp - 1), self.size) if bp else 0
        in_top = addr >= self.size - size
        return in_top != bool(self.volatile[1] & 0x40)

    def answer(self, opcode):
        """Bytes the flash returns after an opcode."""
        if self.busy and opcode not in READ_STATUS:
            return b''
        if opcode == 0x9F:
            return self.jedec
        if opcode == 0x05:
            status = self.volatile[0] & ~(WIP | WEL) | (WIP if self.busy else 0) | (WEL if self.wel else 0)
            self.busy = max(0, self.busy - 1)
            return bytes([status])
        return bytes([{0x35: self.volatile[1], 0x15: 0x20}.get(opcode, 0xFF)])

    def execute(self, sent):
        """Carry out a finished command (opcode and everything sent after it)."""
        opcode, body = sent[0], sent[1:]
        if opcode not in READ_ONLY:
            self.log.append((opcode, int.from_bytes(body[:3], 'big') if opcode in (0x20, 0x02) else None))
        if self.busy:
            return                                     # erase or program is running: only status reads work
        if opcode == 0x06:
            self.wel = True
        elif opcode == 0x04:
            self._clear_wel()
        elif opcode == 0x50:
            self.volatile_enable = True
        elif opcode == 0x01:
            self._write_status(body[:2])
        elif opcode in (0x20, 0x02):
            self._modify(opcode, int.from_bytes(body[:3], 'big'), body[3:])
        if opcode == self.wel_sticks_after:
            self.wel = self.wel_stuck = True

    def _clear_wel(self):
        self.wel = self.wel_stuck

    def _write_status(self, registers):
        if self.wel or self.volatile_enable:
            self.volatile[:] = registers
        if self.wel:
            self.nonvolatile[:] = registers
            self.nonvolatile_writes += 1
        self.volatile_enable = False
        self._clear_wel()

    def _modify(self, opcode, addr, data):
        if not self.wel or self.is_protected(addr):
            return                                     # the chip ignores the command without any error
        if opcode == 0x20:
            start = addr & ~0xFFF
            self.data[start:start + 0x1000] = b'\xff' * 0x1000
        else:
            page = {}
            for i, value in enumerate(data):           # the 256-byte page buffer wraps: the last bytes win
                page[(addr & ~0xFF) | (addr + i & 0xFF)] = value
            for position, value in page.items():
                self.data[position] &= value           # programming can only clear bits
        self.busy = self.busy_polls[opcode]
        self._clear_wel()


class Chip:
    """ATJ2157 RAM, SPI controller and the ROM functions used by payload/spi_rom.h."""

    def __init__(self, flash, rom=ROM):
        self.flash = flash                             # None = no SPI NOR on the board (like the RUIZU X02 unit)
        self.bank = 0
        self.regs = {CTL: 0, STAT: 0x10, LEN: 0}
        self.sent, self.reply, self.key_state = bytearray(), b'', None
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        self.uc.mem_map(0, 0x10000)
        self.uc.mem_write(0, rom)
        self.uc.mem_map(RAM_BASE, RAM_SIZE)
        self.uc.mmio_map(SPI_BASE, 0x1000, self._reg_read, None, self._reg_write, None)
        self.rom = {0x1AB4: self._rom_init, 0x383C: self._rom_pinmux, 0x31AC: self._rom_read_id,
                    0x2224: self._rom_read_sector, 0x28D8: lambda *_: None, 0x3C8C: lambda *_: 0}
        self.uc.hook_add(UC_HOOK_CODE, self._on_rom_code, begin=0, end=0xFFFF)

    # RAM access for the host side
    def write_ram(self, addr, data):
        self.uc.mem_write(addr, bytes(data))

    def read_ram(self, addr, size):
        return bytes(self.uc.mem_read(addr, size))

    def run(self, payload=None, args=()):
        """Load a payload, call it like adfus does and return the result block it points to."""
        if payload is not None:
            self.write_ram(CODE, payload)
        if args:
            self.write_ram(0x120000, struct.pack('<%dI' % len(args), *args))
        self.uc.ctl_flush_tb()                         # drop code translated from the previous payload
        done = 0xF000
        self.uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(UC_ARM_REG_LR, done | 1)
        self.uc.emu_start(CODE | 1, done, timeout=30_000_000)
        if self.uc.reg_read(UC_ARM_REG_PC) & ~1 != done:
            raise RuntimeError('the payload did not return')
        self._finish_command()
        addr, size = struct.unpack('<II', self.read_ram(self.uc.reg_read(UC_ARM_REG_R0), 8))
        return self.read_ram(addr, size)

    # SPI controller
    def _present(self):
        return self.flash is not None and self.bank == 0

    def _finish_command(self):
        if self.sent and self._present():
            self.flash.execute(bytes(self.sent))
        self.sent, self.reply = bytearray(), b''

    def _reg_write(self, _uc, offset, _size, value, _user):
        if offset == CTL:
            if value & CTL_FIFO_RESET and not self.regs[CTL] & CTL_FIFO_RESET:
                self._finish_command()
            if not value & CTL_TX_SCRAMBLE:
                self.key_state = None
            elif self.key_state is None:
                self.key_state = spi_scrambler.INIT    # the scrambler restarts at every command
        elif offset == TXD:
            byte = value & 0xFF
            if self.key_state is not None:
                key = spi_scrambler.key_byte(self.key_state)
                self.key_state = spi_scrambler.next_state(self.key_state, byte)
                byte ^= key
            self.sent.append(byte)
            if len(self.sent) == 1 and self._present():
                self.reply = self.flash.answer(byte)
        self.regs[offset] = value

    def _reg_read(self, _uc, offset, _size, _user):
        if offset == RXD:
            if not self.reply:
                return 0xFF                            # nothing drives the bus
            value, self.reply = self.reply[0], self.reply[1:]
            return value
        return self.regs.get(offset, 0)

    # ROM functions: do the work here, then let a `bx lr` return to the payload
    def _on_rom_code(self, uc, address, _size, _user):
        function = self.rom.get(address)
        if function is None:
            return
        result = function(*(uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))
        uc.reg_write(UC_ARM_REG_R0, result or 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _rom_init(self, *_):
        self._finish_command()
        self.write_ram(CFG_DESCRAMBLE, bytes(4))

    def _rom_pinmux(self, bank, *_):
        self._finish_command()
        self.bank = bank

    def _rom_read_id(self, *_):
        return 0 if self._present() else 1

    def _rom_read_sector(self, addr, size, buffer):
        self._finish_command()
        data = b'\xff' * size
        if self._present() and not self.flash.busy:
            start = addr % self.flash.size             # the flash ignores higher address bits
            data = bytes(self.flash.data[start:start + size])
        if self.read_ram(CFG_DESCRAMBLE, 1) != b'\0':
            data = spi_scrambler.transform(data, decode=True)
        self.write_ram(buffer, data)
        return 0


class Player:
    """What actions_dump sees on USB: the mode, whether adfus runs, and the faults to rehearse."""

    def __init__(self, chip, mode='adfu', adfus=True, chip_id=ATJ2157, uses=None):
        self.chip, self.mode, self.adfus, self.chip_id = chip, mode, adfus, chip_id
        self.uses = dict(uses or {})                   # how many times every command was used

    def _planned(self, variable, command):
        """The rest of the fault description if this use of the command has the fault, else None. See the docstring."""
        name, number, *rest = os.environ.get(variable, '').split(':') + ['']
        return rest if name == command and (not number or int(number) == self.uses[command]) else None

    def command(self, words, usb_id=ADFU_ID):
        """Run one command from the front of the list `words` and remove it."""
        if usb_id != (NORMAL_ID if self.mode == 'normal' else ADFU_ID):
            sys.exit('libusb_open_device failed')
        name = words.pop(0)
        self.uses[name] = self.uses.get(name, 0) + 1
        if self._planned('SIM_FAIL', name) is not None:
            sys.exit('simulated USB failure in %s' % name)
        if self._planned('SIM_SILENT', name) is not None:
            print('unexpected status', file=sys.stderr)
            words.clear()
            return
        function = getattr(self, '_' + name, None) if name in COMMANDS else None
        if function is None:
            sys.exit('player_sim: unknown command %s' % name)
        if name in NEEDS_ADFUS and not self.adfus:
            sys.exit('unexpected status: adfus does not run')
        function(*(words.pop(0) for _ in range(COMMANDS[name])))

    def _chip(self, _number):
        pass

    def _adfu_reboot(self):
        self.mode, self.adfus = 'adfu', False
        if self.chip.flash:
            self.chip.flash.wel = True                 # the tested player reads SR1 = 0x0A after ADFU entry

    def _adfu_info(self):
        answer = b'\0CADFUD' + self.chip_id.to_bytes(2, 'big') + b'A' + bytes(8)
        print('result (18):', *(answer[o:o + 16].hex(' ') for o in (0, 16)), sep='\n', file=sys.stderr)

    def _simple_switch(self, _addr, path):
        Path(path).read_bytes()
        self.adfus = True

    def _write_mem(self, addr, offset, size, path):    # size 0 = the rest of the file
        data = Path(path).read_bytes()[int(offset, 0):]
        self.chip.write_ram(int(addr, 0), data[:int(size, 0) or None])

    def _exec_ret(self, _addr, _arg):
        self.chip.run()

    def _simple_exec(self, _addr, path, _arg):
        print('result:', self.chip.run(Path(path).read_bytes()).hex(' ', 4))

    def _read_mem2(self, addr, size, path):
        data = bytearray(self.chip.read_ram(int(addr, 0), int(size, 0)))
        flip = self._planned('SIM_FLIP', 'read_mem2')
        if flip is not None:
            values = [int(text, 0) for text in flip if text]
            offset, mask = values + [len(data) // 2, 1][len(values):]
            data[offset] ^= mask
        if self._planned('SIM_SHORT', 'read_mem2') is not None:
            del data[len(data) // 2:]
        Path(path).write_bytes(data)
        self.chip.write_ram(CODE, b'\0' * 64)          # the real one puts its copy stub over the payload


# command -> number of its arguments
COMMANDS = {'chip': 1, 'adfu_reboot': 0, 'adfu_info': 0, 'simple_switch': 2, 'write_mem': 4, 'exec_ret': 2,
            'simple_exec': 3, 'read_mem2': 3}
NEEDS_ADFUS = {'exec_ret', 'simple_exec', 'read_mem2'}
FLASH_STATE = ('nonvolatile', 'volatile', 'wel', 'nonvolatile_writes')


def load(folder):
    state = json.loads((folder / 'state.json').read_text())
    flash = None
    if state['spi_nor']:
        flash = Flash((folder / 'flash.bin').read_bytes())
        for name in FLASH_STATE:
            setattr(flash, name, state[name])
    chip = Chip(flash, (folder / 'rom.bin').read_bytes())
    chip.write_ram(RAM_BASE, (folder / 'ram.bin').read_bytes())
    return Player(chip, state['mode'], state['adfus'], state['chip_id'], state['uses'])


def save(folder, player):
    folder.mkdir(parents=True, exist_ok=True)
    chip = player.chip
    state = {'mode': player.mode, 'adfus': player.adfus, 'chip_id': player.chip_id, 'uses': player.uses,
             'spi_nor': chip.flash is not None}
    (folder / 'rom.bin').write_bytes(chip.uc.mem_read(0, 0x10000))
    (folder / 'ram.bin').write_bytes(chip.read_ram(RAM_BASE, RAM_SIZE))
    if chip.flash:
        state.update({name: getattr(chip.flash, name) for name in FLASH_STATE})
        (folder / 'flash.bin').write_bytes(chip.flash.data)
    (folder / 'state.json').write_text(json.dumps(state))
    with open(folder / 'commands.log', 'a', encoding='ascii') as log:
        for opcode, addr in chip.flash.log if chip.flash else ():
            log.write('%02x %s\n' % (opcode, '-' if addr is None else '%#x' % addr))


def create(folder, image, mode='adfu'):
    flash = Flash(image)
    flash.wel = mode == 'adfu'                         # see _adfu_reboot
    save(folder, Player(Chip(flash), mode, adfus=mode == 'adfu'))


def main(argv=None):
    words = list(sys.argv[1:] if argv is None else argv)
    folder = Path(os.environ.get('SIM_DIR', 'sim_player'))
    if words[:1] == ['new'] and (len(words) == 2 or words[2:] == ['normal']):
        create(folder, Path(words[1]).read_bytes(), *words[2:])
        return 0
    options = {'--id': ADFU_ID, '--wait': '0'}
    while words and words[0] in options:
        options[words[0]] = words[1]
        del words[:2]
    if not words or words[0] not in COMMANDS:
        print(__doc__)
        return 0 if words[:1] in (['-h'], ['--help']) else 2
    player = load(folder)
    try:
        while words:
            player.command(words, options['--id'])
    finally:
        save(folder, player)                           # also after a simulated failure, like a real player
    return 0


if __name__ == '__main__':
    sys.exit(main())
