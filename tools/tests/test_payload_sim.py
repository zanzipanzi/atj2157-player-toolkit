"""Run the compiled payloads and the host scripts against the simulated player (payload/sim/player_sim.py).

This proves that the code does what the notes describe. It does not prove anything about real hardware.
Needs `make -C payload` and unicorn; skipped without them, unless SIM_REQUIRED=1 (set in CI).
"""
import hashlib
import json
import os
import random
import shutil
import struct
import subprocess

import pytest

import simulator
from simulator import PAYLOAD

simulator.require()

import fnt_add_ukr  # noqa: E402
import fnt_patch  # noqa: E402
import lfi_replace  # noqa: E402
import player_sim as sim  # noqa: E402
import rehearse  # noqa: E402
import spi_scrambler  # noqa: E402

UNPR, ALLW = 0x554E5052, 0x414C4C57
FONT, FREE = 0xEE000, 0x3E3000


def payload(name):
    return (PAYLOAD / (name + '.bin')).read_bytes()


def words(block):
    return struct.unpack('<%dI' % (len(block) // 4), block)


# --- the payloads themselves -------------------------------------------------------------------------------------

@pytest.fixture
def chip():
    return sim.Chip(sim.Flash(b'\xff' * sim.FLASH_SIZE))


@pytest.fixture
def data(chip):
    block = random.Random(1).randbytes(4096)
    chip.write_ram(0x121000, block)
    return block


def write(chip, addr, scramble=1, dry=0, allow=0, unprotect=0, size=4096):
    status = words(chip.run(payload('spiwrite'), [addr, size, 0, scramble, dry, allow, unprotect]))
    return {'err': status[1], 'erase_loops': status[4]}


def test_spistat_reads_id_and_status(chip):
    result = chip.run(payload('spistat'), [0])
    assert bytes.fromhex('c84016') in result
    assert chip.flash.log == [], 'spistat must not send any command that changes the flash'


def test_spiid_with_and_without_spi_flash(chip):
    """Words 2 + 6 * bank ...: bank number, ROM verdict (0 = present), JEDEC id."""
    found = words(chip.run(payload('spiid')))
    assert found[2:4] == (0, 0) and list(found[4].to_bytes(4, 'little')[:1]) == [0xC8]
    assert found[9] != 0 and found[15] != 0, 'the flash is on pin bank 0 only'
    absent = words(sim.Chip(None).run(payload('spiid')))
    assert absent[3] and absent[9] and absent[15], 'no SPI NOR on any bank, as on the RUIZU X02 unit'


@pytest.mark.parametrize('descramble', [0, 1])
def test_spiread(chip, descramble):
    stored = random.Random(2).randbytes(4096)
    chip.flash.data[FONT:FONT + 4096] = stored
    got = chip.run(payload('spiread'), [FONT, 4096, 0, descramble, 0])
    assert got == (spi_scrambler.transform(stored, True) if descramble else stored)
    assert chip.flash.log == []


def test_protected_sector_is_ignored_without_an_error(chip, data):
    status = write(chip, FONT)
    assert status['err'] == 0 and status['erase_loops'] == 0     # erase_loops is the only signal
    assert set(chip.flash.data) == {0xFF}


def test_volatile_unprotect_write_and_restore(chip, data):
    status = write(chip, FONT, unprotect=UNPR)
    assert status['err'] == 0 and status['erase_loops'] > 0
    assert chip.flash.data[FONT:FONT + 4096] == spi_scrambler.transform(data, False)
    assert chip.flash.nonvolatile == [0x08, 0x40], 'the permanent protection bits must never change'
    assert chip.flash.volatile == [0x08, 0x40], 'the protection is restored after the write'


def test_unprotect_after_adfu_entry_leaves_the_permanent_bits_alone(chip, data):
    """The tested player reads SR1 = 0x0A after ADFU entry: WEL is already set before the first command."""
    chip.flash.wel = True
    status = write(chip, FONT, unprotect=UNPR)
    assert status['err'] == 0 and status['erase_loops'] > 0
    assert chip.flash.nonvolatile_writes == 0
    assert chip.flash.volatile == [0x08, 0x40]


def test_unprotect_stops_if_wel_stays_set(chip, data):
    chip.flash.wel = chip.flash.wel_stuck = True
    assert write(chip, FONT, unprotect=UNPR) == {'err': 7, 'erase_loops': 0}
    assert {opcode for opcode, _ in chip.flash.log} == {0x04}, 'nothing may follow the failed write disable'
    assert set(chip.flash.data) == {0xFF}


def test_protection_is_not_restored_through_the_permanent_copy(chip, data):
    """WEL gets stuck during the write: report it and leave the restore to the power cycle."""
    chip.flash.wel_sticks_after = 0x02
    assert write(chip, FONT, unprotect=UNPR)['err'] == 6
    assert chip.flash.nonvolatile_writes == 0
    chip.flash.power_cycle()
    assert chip.flash.volatile == [0x08, 0x40]


@pytest.fixture(scope='module')
def impatient_spiwrite(tmp_path_factory):
    """spiwrite.c built with a limit of 50 status polls: the real limit of 2 million is too slow to emulate."""
    if not (shutil.which('arm-none-eabi-gcc') and shutil.which('make')):
        if os.environ.get('SIM_REQUIRED') == '1':
            raise RuntimeError('missing: arm-none-eabi-gcc or make')
        pytest.skip('needs arm-none-eabi-gcc')
    folder = tmp_path_factory.mktemp('impatient')
    for pattern in ('*.c', '*.h', '*.s', '*.ld', 'Makefile'):
        for source in PAYLOAD.glob(pattern):
            shutil.copy(source, folder)
    subprocess.run(['make', 'CC=arm-none-eabi-gcc -DWIP_BOUND=50u', 'spiwrite.bin'], cwd=folder, check=True,
                   capture_output=True)
    return (folder / 'spiwrite.bin').read_bytes()


ERASE, PROGRAM, ENDLESS = 0x20, 0x02, 10 ** 9
ERASE_TIMEOUT, PROGRAM_TIMEOUT, STILL_UNPROTECTED = 1, 2, 4


@pytest.mark.parametrize('opcode, polls, err, faults', [
    (ERASE, 75, 3, ERASE_TIMEOUT),                     # late, but done before the protection is restored
    (PROGRAM, 75, 4, PROGRAM_TIMEOUT),
    (ERASE, ENDLESS, 3, ERASE_TIMEOUT | STILL_UNPROTECTED),
    (PROGRAM, ENDLESS, 4, PROGRAM_TIMEOUT | STILL_UNPROTECTED),
])
def test_timeout_and_the_protection(chip, data, impatient_spiwrite, opcode, polls, err, faults):
    """A busy flash ignores everything but status reads, so the payload has to wait before it restores."""
    chip.flash.busy_polls[opcode] = polls
    status = words(chip.run(impatient_spiwrite, [FONT, 4096, 0, 1, 0, 0, UNPR]))
    assert (status[1], status[7]) == (err, faults)
    assert chip.flash.volatile == ([0x00, 0x00] if faults & STILL_UNPROTECTED else [0x08, 0x40])
    assert chip.flash.nonvolatile_writes == 0
    sent = [op for op, _ in chip.flash.log]
    assert sent.count(PROGRAM) == (0 if opcode == ERASE else 1), 'stop at the first timeout'
    assert sent.count(0x01) == (1 if faults & STILL_UNPROTECTED else 2), 'no status write while the flash is busy'


def test_unrestored_protection_has_its_own_flag(chip, data):
    chip.flash.wel_sticks_after = PROGRAM
    status = words(chip.run(payload('spiwrite'), [FONT, 4096, 0, 1, 0, 0, UNPR]))
    assert (status[1], status[7]) == (6, STILL_UNPROTECTED)


def test_busy_flash_ignores_commands():
    flash = sim.Flash(b'\0' * 0x10000, sr1=0, sr2=0)
    flash.execute(b'\x06')
    flash.execute(b'\x20\0\0\0')
    flash.execute(b'\x06')
    flash.execute(b'\x02\0\0\0\x55')
    assert not flash.wel and flash.data[0] == 0xFF, 'the write enable and the program came too early'


@pytest.mark.parametrize('opcode', [0xC7, 0x60, 0xD8, 0x52, 0x31, 0x11, 0x44, 0x42, 0xB9, 0x66, 0x99])
def test_log_shows_commands_the_model_does_not_know(opcode):
    flash = sim.Flash(b'\0' * 0x10000)
    flash.execute(bytes([opcode, 0, 0, 0]))
    assert [op for op, _ in flash.log] == [opcode], 'an empty log must mean that only reads were sent'


def test_dry_run_sends_nothing(chip, data):
    assert write(chip, FONT, dry=1, unprotect=UNPR)['err'] == 0x10
    assert chip.flash.log == []


@pytest.mark.parametrize('addr, kwargs', [
    (0x0, {'unprotect': UNPR}),                        # boot sector, not in the whitelist
    (0x12000, {'unprotect': UNPR}),                    # firmware, not in the whitelist
    (FREE, {}),                                        # free sector needs the explicit override
    (FONT + 0x100, {'unprotect': UNPR}),               # not aligned
    (FONT, {'unprotect': UNPR, 'size': 8192}),         # more than one sector
])
def test_refused_writes_send_nothing(chip, data, addr, kwargs):
    assert write(chip, addr, **kwargs)['err'] not in (0, 0x10)
    assert chip.flash.log == []


def test_the_override_never_removes_the_protection(chip, data):
    status = write(chip, 0x12000, allow=ALLW, unprotect=UNPR)
    assert status['erase_loops'] == 0 and set(chip.flash.data) == {0xFF}
    assert not {0x50, 0x01} & {opcode for opcode, _ in chip.flash.log}


# --- the host scripts --------------------------------------------------------------------------------------------

@pytest.fixture(scope='module')
def factory(tmp_path_factory):
    """One prepared folder with dumps and both target images; every test works on a copy."""
    folder = tmp_path_factory.mktemp('rehearsal') / 'player'
    rehearse.prepare(folder)
    raw = (folder / 'factory_raw.bin').read_bytes()
    plain = spi_scrambler.transform(raw, True)
    (folder / 'dump_raw.bin').write_bytes(raw)
    (folder / 'dump_plain.bin').write_bytes(plain)
    donor = (folder / 'donor.FON').read_bytes()
    russian = fnt_patch.patch(plain[0xE9C00:0xE9C00 + 267776], donor)
    ukrainian, _ = fnt_add_ukr.add_ukrainian(russian, donor)
    for name, font in (('russian', russian), ('ukrainian', ukrainian)):
        (folder / (name + '.bin')).write_bytes(lfi_replace.replace_file(plain, rehearse.LFI, 'NEW_M.FNT', font))
    return folder


@pytest.fixture
def player(factory, tmp_path):
    folder = tmp_path / 'player'
    subprocess.run(['cp', '-r', str(factory), str(folder)], check=True)

    def run(script, answers='', **env):
        return subprocess.run(['./' + script], cwd=folder, input=answers, capture_output=True, text=True,
                              env={**os.environ, **{k: str(v) for k, v in env.items()}}, timeout=120)
    run.folder = folder
    run.flash = lambda: (folder / 'sim_player/flash.bin').read_bytes()
    run.raw = (folder / 'factory_raw.bin').read_bytes()
    run.write_log = lambda: (folder / 'sim_player/commands.log').read_text()
    run.state = lambda: json.loads((folder / 'sim_player/state.json').read_text())
    return run


def same_firmware(flash, target_plain):
    """The font sectors and the LFI head hold the scrambled target."""
    want = spi_scrambler.transform(target_plain[0xE9000:0xEF000], False)
    head = spi_scrambler.transform(target_plain[0x11000:0x12000], False)
    return flash[0xE9000:0xEF000] == want and flash[0x11000:0x12000] == head


RUS = '0xEE000 0x11000'
UKR = '0xEE000 0xE9000 0xEA000 0x11000'


@pytest.mark.parametrize('f68', [0, 1])
def test_dump_script(player, f68):
    done = player('dump_spi.sh', F68=f68, SIZE=0x14000, OUT='part.bin')
    assert done.returncode == 0, done.stderr
    raw = player.raw[:0x14000]
    assert (player.folder / 'part.bin').read_bytes() == (spi_scrambler.transform(raw, True) if f68 else raw)
    assert player.write_log() == ''


def test_dump_script_stops_when_usb_fails(player):
    done = player('dump_spi.sh', SIZE=0x8000, OUT='part.bin', SIM_FAIL='read_mem2')
    assert done.returncode != 0
    assert not (player.folder / 'part.bin').exists()


def test_free_sector_script(player):
    done = player('test_free_sector.sh')
    assert done.returncode == 0 and 'ALL PASS' in done.stdout, done.stdout + done.stderr
    assert player.flash() == player.raw


def test_free_sector_script_refuses_protected_and_used_sectors(player):
    assert 'protected' in player('test_free_sector.sh', T='0x3DD000').stderr
    flash = bytearray(player.raw)
    flash[FREE + 5] = 0
    (player.folder / 'sim_player/flash.bin').write_bytes(flash)
    assert 'not erased' in player('test_free_sector.sh').stderr
    assert player.write_log() == ''


@pytest.mark.parametrize('target, sectors', [('russian.bin', RUS), ('ukrainian.bin', UKR)])
def test_apply_and_roll_back(player, target, sectors):
    env = {'TARGET': target, 'SECTORS': sectors}
    done = player('apply_font_fix.sh', DRY=1, **env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert player.write_log() == '' and player.flash() == player.raw

    done = player('apply_font_fix.sh', 'yes\n' * 4, **env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert same_firmware(player.flash(), (player.folder / target).read_bytes())
    changed = lfi_replace.changed_sectors(player.raw, player.flash())
    assert changed == sorted(int(s, 0) for s in sectors.split())

    done = player('apply_font_fix.sh', 'yes\n', ROLLBACK=1, **env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert player.flash() == player.raw
    assert player.state()['nonvolatile_writes'] == 0


def test_apply_needs_the_word_yes(player):
    done = player('apply_font_fix.sh', 'y\n', TARGET='russian.bin')
    assert done.returncode != 0
    assert player.flash() == player.raw


def test_apply_stops_if_the_dump_is_not_this_player(player):
    other = bytearray(player.raw)
    other[FONT] ^= 1
    (player.folder / 'sim_player/flash.bin').write_bytes(other)
    done = player('apply_font_fix.sh', 'yes\n' * 2, TARGET='russian.bin')
    assert done.returncode != 0 and 'differs' in done.stderr
    assert player.write_log() == ''


def test_apply_wants_the_lfi_head_last(player):
    done = player('apply_font_fix.sh', 'yes\n' * 2, TARGET='russian.bin', SECTORS='0x11000 0xEE000')
    assert done.returncode != 0 and 'last' in done.stderr


def test_interrupted_write_prints_the_full_rollback_command(player):
    """The player answers the first sector, then the second confirmation is refused."""
    done = player('apply_font_fix.sh', 'yes\nno\n', TARGET='ukrainian.bin', SECTORS=UKR)
    assert done.returncode != 0
    assert 'SECTORS="%s"' % UKR in done.stdout and 'ROLLBACK=1' in done.stdout
    assert player.flash() != player.raw
    done = player('apply_font_fix.sh', 'yes\n', SECTORS=UKR, ORIG_RAW='dump_raw.bin', ROLLBACK=1)
    assert done.returncode == 0 and player.flash() == player.raw


def test_rollback_fails_loudly_when_usb_fails(player):
    done = player('apply_font_fix.sh', 'yes\n', ROLLBACK=1, SIM_FAIL='exec_ret')
    assert done.returncode != 0 and 'rollback done' not in done.stdout


@pytest.mark.parametrize('name, sha256', [
    ('spiid', 'de27552e1e139136aee138269b85321e7ab8abbd2459f7efeb72c7f3623f99b0'),
    ('spistat', 'c6e983ce6cd11296adc64c056072f6d09c0c40714c82c900a3219fd138ab9f1b'),
    ('spiread', '950b4e7015bd29326f41a665bba70ad3a172a075572df2492d5d3df779f0f75b'),
])
def test_read_only_payloads_equal_the_ones_run_on_hardware(name, sha256):
    """The bytes depend on the compiler, so compare only with the version that built the release."""
    compiler = shutil.which('arm-none-eabi-gcc')
    if not compiler:
        pytest.skip('the compiler that built the payloads is not in PATH')
    version = subprocess.run([compiler, '-dumpfullversion'], capture_output=True, text=True, check=False)
    if version.stdout.strip() != '13.2.1':
        pytest.skip('built with another compiler version')
    assert hashlib.sha256(payload(name)).hexdigest() == sha256
