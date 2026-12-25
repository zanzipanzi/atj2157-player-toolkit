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
  player_sim.py new <raw_image>                       create a simulated player with this flash content
  player_sim.py chip 2157 <command> ...               the actions_dump commands the host scripts use:
      simple_switch, write_mem, exec_ret, read_mem2, simple_exec
  SIM_FAIL=<command> makes that command fail, to rehearse a lost USB connection.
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
JEDEC = b'\xc8\x40\x16'


class Flash:
    """GD25Q32: only the commands the payloads send, with volatile and non-volatile status registers.

    The real chip was never tested with 0x50 while WEL is set. The model takes the bad case: a status write (0x01)
    with WEL set always changes the non-volatile copy, whether 0x50 was sent or not.
    """

    def __init__(self, image, sr1=0x08, sr2=0x40):
        if len(image) != FLASH_SIZE:
            raise ValueError('the flash image must be 4 MiB')
        self.data = bytearray(image)
        self.nonvolatile = [sr1, sr2]
        self.volatile = [sr1, sr2]
        self.wel = self.volatile_enable = False
        self.wel_sticks_after = None                   # fault: after this opcode WEL is set and cannot be cleared
        self.wel_stuck = False
        self.nonvolatile_writes = 0
        self.busy = 0
        self.log = []                                  # every state-changing opcode, with its address

    def power_cycle(self):
        self.volatile = list(self.nonvolatile)
        self.wel = self.volatile_enable = False

    def is_protected(self, addr):
        """BP2..BP0 with TB = SEC = 0: the top 64 KiB << (BP - 1). CMP inverts the choice."""
        bp = self.volatile[0] >> 2 & 7
        size = min(0x10000 << (bp - 1), FLASH_SIZE) if bp else 0
        in_top = addr >= FLASH_SIZE - size
        return in_top != bool(self.volatile[1] & 0x40)

    def answer(self, opcode):
        """Bytes the flash returns after an opcode."""
        if opcode == 0x9F:
            return JEDEC
        if opcode == 0x05:
            status = self.volatile[0] & ~(WIP | WEL) | (WIP if self.busy else 0) | (WEL if self.wel else 0)
            self.busy = max(0, self.busy - 1)
            return bytes([status])
        return bytes([{0x35: self.volatile[1], 0x15: 0x20}.get(opcode, 0xFF)])

    def execute(self, sent):
        """Carry out a finished command (opcode and everything sent after it)."""
        opcode, body = sent[0], sent[1:]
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
        if opcode in (0x01, 0x04, 0x06, 0x50, 0x20, 0x02):
            self.log.append((opcode, int.from_bytes(body[:3], 'big') if opcode in (0x20, 0x02) else None))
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
        self.busy = BUSY_POLLS
        self._clear_wel()


class Chip:
    """ATJ2157 RAM, SPI controller and the ROM functions used by payload/spi_rom.h."""

    def __init__(self, flash):
        self.flash = flash                             # None = no SPI NOR on the board (like the RUIZU X02 unit)
        self.bank = 0
        self.regs = {CTL: 0, STAT: 0x10, LEN: 0}
        self.sent, self.reply, self.key_state = bytearray(), b'', None
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        self.uc.mem_map(0, 0x10000)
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
        start = addr % FLASH_SIZE                      # the 4 MiB chip ignores higher address bits
        data = bytes(self.flash.data[start:start + size]) if self._present() else b'\xff' * size
        if self.read_ram(CFG_DESCRAMBLE, 1) != b'\0':
            data = spi_scrambler.transform(data, decode=True)
        self.write_ram(buffer, data)
        return 0


def load(folder):
    state = json.loads((folder / 'state.json').read_text())
    flash = Flash((folder / 'flash.bin').read_bytes())
    flash.nonvolatile, flash.volatile, flash.wel = state['nonvolatile'], state['volatile'], state['wel']
    flash.nonvolatile_writes = state['nonvolatile_writes']
    chip = Chip(flash)
    chip.write_ram(RAM_BASE, (folder / 'ram.bin').read_bytes())
    return chip


def save(folder, chip):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'flash.bin').write_bytes(chip.flash.data)
    (folder / 'ram.bin').write_bytes(chip.read_ram(RAM_BASE, RAM_SIZE))
    (folder / 'state.json').write_text(json.dumps(
        {'nonvolatile': chip.flash.nonvolatile, 'volatile': chip.flash.volatile, 'wel': chip.flash.wel,
         'nonvolatile_writes': chip.flash.nonvolatile_writes}))
    with open(folder / 'commands.log', 'a', encoding='ascii') as log:
        for opcode, addr in chip.flash.log:
            log.write('%02x %s\n' % (opcode, '-' if addr is None else '%#x' % addr))


def run_commands(chip, words, fail=None):
    """The subset of the actions_dump command line that payload/host/*.sh uses."""
    words = list(words)
    while words:
        command = words.pop(0)
        if command == fail:
            sys.exit('simulated USB failure in %s' % command)
        if command == 'simple_switch':                 # <addr> <file>: starting adfus changes nothing here
            del words[:2]
        elif command == 'write_mem':                   # <addr> <file offset> <size, 0 = all> <file>
            addr, offset, size, path = (words.pop(0) for _ in range(4))
            data = Path(path).read_bytes()[int(offset, 0):]
            chip.write_ram(int(addr, 0), data[:int(size, 0) or None])
        elif command == 'exec_ret':                    # <addr> <arg>
            del words[:2]
            chip.run()
        elif command == 'simple_exec':                 # <addr> <file> <arg>
            _, path, _ = (words.pop(0) for _ in range(3))
            print('result:', chip.run(Path(path).read_bytes()).hex(' ', 4))
        elif command == 'read_mem2':                   # <addr> <size> <file>
            addr, size, path = (words.pop(0) for _ in range(3))
            Path(path).write_bytes(chip.read_ram(int(addr, 0), int(size, 0)))
            chip.write_ram(CODE, b'\0' * 64)           # the real one puts its copy stub over the payload
        else:
            sys.exit('player_sim: unknown command %s' % command)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    folder = Path(os.environ.get('SIM_DIR', 'sim_player'))
    if len(argv) == 2 and argv[0] == 'new':
        flash = Flash(Path(argv[1]).read_bytes())
        flash.wel = True                               # the tested player reads SR1 = 0x0A after ADFU entry
        save(folder, Chip(flash))
        return 0
    if argv[:2] != ['chip', '2157']:
        print(__doc__)
        return 0 if argv[:1] in (['-h'], ['--help']) else 2
    chip = load(folder)
    run_commands(chip, argv[2:], os.environ.get('SIM_FAIL'))
    save(folder, chip)
    return 0


if __name__ == '__main__':
    sys.exit(main())
