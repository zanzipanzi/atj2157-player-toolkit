"""The read-only acceptance command payload/host/check_player.sh against the simulated player.

A 64 KiB flash keeps the two full reads short: check_player.sh takes the size from the JEDEC id.
Every test ends with a verdict and an exit code: 0 suitable, 3 not suitable, 4 not determined.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess

import pytest
import simulator

simulator.require()

import player_sim as sim  # noqa: E402
import rehearse  # noqa: E402
import spi_scrambler  # noqa: E402

SUITABLE, NOT_SUITABLE, NOT_DETERMINED = 0, 3, 4
ZERO_BLOCKS = 3
ROM_SHA256 = hashlib.sha256(sim.ROM).hexdigest()


def flash_image(zero_blocks=ZERO_BLOCKS):
    """64 KiB as stored on the flash: random blocks and some scrambled blocks of zeros."""
    rng = random.Random(7)
    plain = b''.join(bytes(512) if i < zero_blocks else rng.randbytes(512) for i in range(128))
    return spi_scrambler.transform(plain, decode=False)


@pytest.fixture
def player(tmp_path):
    """A folder as in docs/reproduce.md with a simulated player in normal mode. Returns a function that runs the check."""
    for name in simulator.NAMES:
        shutil.copy(simulator.PAYLOAD / (name + '.bin'), tmp_path)
    for name in ('lib.sh', 'dump_spi.sh', 'check_player.sh'):
        shutil.copy(simulator.PAYLOAD / 'host' / name, tmp_path)
    (tmp_path / 'adfus.bin').write_bytes(b'agent')
    rehearse.make_command(tmp_path)
    rehearse.make_sysfs(tmp_path / 'sysfs')
    (tmp_path / 'mounts').write_text('/dev/sda1 / ext4 rw 0 0\n')
    sim.create(tmp_path / 'sim_player', flash_image(), 'normal')

    def run(answers='yes\n', **env):
        done = subprocess.run(['./check_player.sh'], cwd=tmp_path, input=answers, capture_output=True, text=True,
                              timeout=120, env={**os.environ, 'SYSFS': 'sysfs', 'MOUNTS': 'mounts', 'OUTDIR': 'check',
                                                'SIM_ROM_SHA256': ROM_SHA256, 'USB_WAIT': '1', **env})
        run.report = (tmp_path / 'check/report.txt').read_text()
        return done

    def change_state(**values):
        state.write_text(json.dumps({**json.loads(state.read_text()), **values}))
    state = tmp_path / 'sim_player/state.json'
    run.folder, run.change_state = tmp_path, change_state
    run.uses = lambda: json.loads(state.read_text())['uses']
    run.flash_log = lambda: (tmp_path / 'sim_player/commands.log').read_text()
    return run


def field(report, name):
    """The value of a `name: value` line of the report."""
    return re.search(r'^%s: +(.*)$' % re.escape(name), report, re.M).group(1)


def assert_verdict(done, player, code, verdict, reason):
    assert done.returncode == code, done.stdout + done.stderr
    assert field(player.report, 'VERDICT') == verdict
    assert re.search(reason, field(player.report, 'reason')), player.report
    assert 'VERDICT: ' in done.stdout
    assert player.flash_log() == '', 'the check must not send any command that changes the flash'


def test_suitable_player(player):
    done = player()
    assert_verdict(done, player, SUITABLE, 'suitable', 'SPI NOR')
    raw = flash_image()
    assert (player.folder / 'check/flash_raw_1.bin').read_bytes() == raw
    assert (player.folder / 'check/flash_raw_2.bin').read_bytes() == raw
    sha256 = hashlib.sha256(raw).hexdigest()
    expected = {
        'USB id': '10d6:1101', 'disks': '1', 'chip id': '30 51 (ATJ2157)', 'boot ROM SHA-256': ROM_SHA256,
        'SPI NOR pin bank': '0', 'JEDEC id': 'c8 40 10', 'SR1 SR2 SR3': '0x0a 0x40 0x20', 'flash size': '65536 bytes',
        'raw read 1 SHA-256': sha256, 'raw read 2 SHA-256': sha256, 'zero block fingerprint': 'found in 3 blocks',
    }
    assert {name: field(player.report, name).strip() for name in expected} == expected


def test_report_names_every_tool_by_hash(player):
    player()
    for name in ('actions_dump', 'adfus.bin', 'spiid.bin', 'spistat.bin', 'spiread.bin', 'check_player.sh', 'lib.sh',
                 'dump_spi.sh'):
        assert hashlib.sha256((player.folder / name).read_bytes()).hexdigest() in field(player.report, 'tool ' + name)


def test_simulated_run_cannot_pass_for_a_real_one(player):
    player()
    assert 'simulator' in field(player.report, 'expected ROM')


def test_no_fingerprint_is_a_finding_not_a_rejection(player):
    (player.folder / 'sim_player/flash.bin').write_bytes(flash_image(zero_blocks=0))
    assert_verdict(player(), player, SUITABLE, 'suitable', 'SPI NOR')
    assert field(player.report, 'zero block fingerprint').startswith('not found')


def test_fingerprint_counts_only_whole_blocks(player):
    """The same 8 bytes in the middle of a block are a coincidence, not a scrambled block of zeros."""
    image = bytearray(flash_image(zero_blocks=0))
    image[100:108] = bytes.fromhex('914217dc0c9f1c09')
    (player.folder / 'sim_player/flash.bin').write_bytes(image)
    player()
    assert field(player.report, 'zero block fingerprint').startswith('not found')


def test_wrong_chip_loads_nothing(player):
    player.change_state(chip_id=0x10D6)
    assert_verdict(player(), player, NOT_SUITABLE, 'not suitable', '10 d6')
    assert player.uses() == {'adfu_reboot': 1, 'adfu_info': 1}


def test_different_rom_runs_no_payload(player):
    (player.folder / 'sim_player/rom.bin').write_bytes(bytes(0x10000))
    assert_verdict(player(), player, NOT_SUITABLE, 'not suitable', 'boot ROM')
    assert 'exec_ret' not in player.uses()


def test_the_real_rom_is_expected_by_default(player):
    assert_verdict(player(SIM_ROM_SHA256=''), player, NOT_SUITABLE, 'not suitable', 'boot ROM')


def test_no_spi_nor(player):
    player.change_state(spi_nor=False)
    assert_verdict(player(), player, NOT_SUITABLE, 'not suitable', 'no SPI NOR')
    assert player.uses()['exec_ret'] == 1, 'nothing runs after spiid'


def test_two_reads_that_differ(player):
    """read_mem2 answers: 1 ROM, 2 spiid, 3 spistat, 4..7 first read of the flash, 8..11 the second."""
    assert_verdict(player(SIM_FLIP='read_mem2:9'), player, NOT_DETERMINED, 'not determined', 'two reads differ')
    assert field(player.report, 'raw read 1 SHA-256') != field(player.report, 'raw read 2 SHA-256')
    assert (player.folder / 'check/flash_raw_2.bin').exists()


@pytest.mark.parametrize('lost, reason', [
    ('adfu_reboot', 'adfu_reboot'), ('adfu_info', 'adfu_info'), ('simple_switch', 'adfus'), ('read_mem2:1', 'boot ROM'),
    ('exec_ret:1', 'spiid'), ('read_mem2:2', 'spiid'), ('exec_ret:2', 'spistat'), ('exec_ret:3', 'raw read 1'),
    ('read_mem2:10', 'raw read 2'),
])
def test_lost_usb_answer(player, lost, reason):
    assert_verdict(player(SIM_FAIL=lost), player, NOT_DETERMINED, 'not determined', reason)


def test_nothing_is_loaded_without_the_word_yes(player):
    done = player(answers='y\n')
    assert_verdict(done, player, NOT_DETERMINED, 'not determined', 'not confirmed')
    assert 'simple_switch' not in player.uses()
    assert 'battery' in done.stdout, 'the warning comes before the first program is loaded'


def test_mounted_disk_stops_before_anything_is_sent(player):
    (player.folder / 'mounts').write_text('/dev/simdisk01 /media/card vfat rw 0 0\n')
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'mounted')
    assert player.uses() == {}


@pytest.mark.parametrize('devices, reason', [([], 'no player'), (['1-1', '1-2'], 'more than one')])
def test_needs_exactly_one_player(player, devices, reason):
    shutil.rmtree(player.folder / 'sysfs')
    (player.folder / 'sysfs').mkdir()
    for port in devices:
        rehearse.make_sysfs(player.folder / 'sysfs', port=port)
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', reason)
    assert player.uses() == {}


def test_two_disks_are_recorded(player):
    shutil.rmtree(player.folder / 'sysfs')
    rehearse.make_sysfs(player.folder / 'sysfs', disks=2)
    assert_verdict(player(), player, SUITABLE, 'suitable', 'SPI NOR')
    assert field(player.report, 'disks').startswith('2')


def test_player_already_in_service_mode(player):
    """For example after the hardware key: normal mode cannot be checked, everything else can."""
    shutil.rmtree(player.folder / 'sysfs')
    rehearse.make_sysfs(player.folder / 'sysfs', product_id='10d6')
    player.change_state(mode='adfu')
    assert_verdict(player(), player, SUITABLE, 'suitable', 'SPI NOR')
    assert field(player.report, 'disks').startswith('not checked')
    assert 'adfu_reboot' not in player.uses()


def test_an_older_report_is_never_overwritten(player):
    player()
    first = player.report
    done = player()
    assert done.returncode == 1 and 'already exists' in done.stderr
    assert player.report == first


def test_the_script_has_no_way_to_write():
    text = (simulator.PAYLOAD / 'host/check_player.sh').read_text()
    assert not re.search(r'spiwrite|write_sector|write_flash|UNPROT|ALLOW_ANY', text)
