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
MOUNTINFO = '22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw\n'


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
    (tmp_path / 'mounts').write_text(MOUNTINFO)
    sim.create(tmp_path / 'sim_player', flash_image(), 'normal')

    def run(answers='yes\n', **env):
        done = subprocess.run(['./check_player.sh'], cwd=tmp_path, input=answers, capture_output=True, text=True,
                              timeout=120, env={**os.environ, 'SYSFS': 'sysfs', 'MOUNTS': 'mounts', 'OUTDIR': 'check',
                                                'SIM_ROM_SHA256': ROM_SHA256, 'USB_WAIT': '1', 'DISK_POLL': '0.02',
                                                **env})
        report = tmp_path / 'check/report.txt'
        run.report = report.read_text() if report.exists() else ''
        return done

    def change_state(**values):
        state.write_text(json.dumps({**json.loads(state.read_text()), **values}))
    state = tmp_path / 'sim_player/state.json'
    run.folder, run.change_state = tmp_path, change_state
    run.uses = lambda: json.loads(state.read_text())['uses']
    run.flash_log = lambda: (tmp_path / 'sim_player/commands.log').read_text()
    run.disk = next((tmp_path / 'sysfs').rglob('simdisk0'))
    return run


@pytest.fixture
def broken_tool(tmp_path):
    """Put a program that always fails with this exit code in front of the real one."""
    def install(name, code):
        folder = tmp_path / 'broken'
        folder.mkdir()
        (folder / name).write_text('#!/bin/sh\nexit %d\n' % code)
        (folder / name).chmod(0o755)
        return '%s:%s' % (folder, os.environ['PATH'])
    return install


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
    assert 'simulated player' in field(player.report, 'reason')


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


@pytest.mark.parametrize('silent, reason', [
    ('adfu_info', 'unknown answer'), ('simple_switch', 'adfus|boot ROM'), ('read_mem2:1', 'boot ROM'),
    ('exec_ret:1', 'spiid'), ('read_mem2:2', 'spiid'), ('exec_ret:2', 'spistat'), ('read_mem2:3', 'spistat'),
    ('exec_ret:3', 'raw read 1'), ('read_mem2:4', 'raw read 1'), ('read_mem2:10', 'raw read 2'),
])
def test_usb_error_with_exit_code_0(player, silent, reason):
    """The real actions_dump prints `unexpected status`, skips the other commands and still exits with 0."""
    assert_verdict(player(SIM_SILENT=silent), player, NOT_DETERMINED, 'not determined', reason)


@pytest.mark.parametrize('number, reason', [(1, 'only in part'), (2, 'spiid'), (3, 'spistat'), (4, 'raw read 1')])
def test_short_answer(player, number, reason):
    done = player(SIM_SHORT='read_mem2:%d' % number)
    assert_verdict(done, player, NOT_DETERMINED, 'not determined', reason)


@pytest.mark.parametrize('fault', [{'SIM_SILENT': 'exec_ret'}, {'SIM_SHORT': 'read_mem2'}])
def test_an_old_result_file_is_not_an_answer(player, fault):
    player.change_state(mode='adfu', adfus=True)
    (player.folder / 'result.bin').write_bytes(b'old!' * 24)
    script = '. ./lib.sh; run_payload spiid.bin 0 96 result.bin'
    env = {**os.environ, 'SIM_DIR': 'sim_player'}
    assert subprocess.run(['bash', '-c', script], cwd=player.folder, env=env).returncode == 0
    (player.folder / 'result.bin').write_bytes(b'old!' * 24)
    assert subprocess.run(['bash', '-c', script], cwd=player.folder, env={**env, **fault}).returncode == 1


@pytest.mark.parametrize('flip, reason', [
    ('read_mem2:2:0', 'spiid returned a wrong block'), ('read_mem2:2:92', 'spiid returned a wrong block'),
    ('read_mem2:3:0', 'spistat returned a wrong block'), ('read_mem2:3:32', 'spistat returned a wrong block'),
    ('read_mem2:3:12:0x40', 'does not give a flash size'), ('read_mem2:3:12:0x18', 'does not give a flash size'),
])
def test_damaged_result_block(player, flip, reason):
    """spiid: magic word at byte 0, end marker at 92. spistat: 0 and 32, the size byte of the JEDEC id at 12."""
    assert_verdict(player(SIM_FLIP=flip), player, NOT_DETERMINED, 'not determined', reason)


@pytest.mark.parametrize('value', [0xFF, 0x00])
def test_flash_of_one_repeated_byte(player, value):
    """A dead data line gives the same garbage twice. Two equal reads prove nothing then."""
    (player.folder / 'sim_player/flash.bin').write_bytes(bytes([value]) * 65536)
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'one repeated byte')


def test_failed_search_is_not_reported_as_no_fingerprint(player, broken_tool):
    assert player(PATH=broken_tool('grep', 2)).returncode == SUITABLE
    assert field(player.report, 'zero block fingerprint').startswith('not determined')
    assert field(player.report, 'scrambler').startswith('not determined')


def test_unforeseen_failure_still_ends_with_a_verdict(player, broken_tool):
    """Without a hash the ROM must not count as a different ROM."""
    assert_verdict(player(PATH=broken_tool('sha256sum', 5)), player, NOT_DETERMINED, 'not determined', 'stopped')


def test_nothing_is_loaded_without_the_word_yes(player):
    done = player(answers='y\n')
    assert_verdict(done, player, NOT_DETERMINED, 'not determined', 'not confirmed')
    assert 'simple_switch' not in player.uses()
    assert 'battery' in done.stdout, 'the warning comes before the first program is loaded'


def add_partition(player):
    partition = player.disk / 'simdisk0p1'
    partition.mkdir()
    (partition / 'partition').write_text('1\n')
    (partition / 'dev').write_text('8:17\n')
    return partition


@pytest.mark.parametrize('mount', [
    '40 22 8:16 / /media/card rw - vfat /dev/simdisk0 rw',
    '40 22 8:17 / /media/card rw - vfat /dev/simdisk0p1 rw',
    '40 22 8:17 / /media/card rw - vfat /dev/disk/by-uuid/1234-ABCD rw',
    '40 22 0:55 / /media/card rw - btrfs /dev/simdisk0p1 rw',              # btrfs shows a number of its own
])
def test_mounted_disk_stops_before_anything_is_sent(player, mount):
    add_partition(player)
    (player.folder / 'mounts').write_text(MOUNTINFO + mount + '\n')
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'mounted')
    assert player.uses() == {}


def test_disk_used_by_another_block_device(player):
    (add_partition(player) / 'holders/dm-0').mkdir(parents=True)
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'in use')
    assert player.uses() == {}


@pytest.mark.parametrize('mounts', ['missing', 'empty'])
def test_unreadable_list_of_mounts(player, mounts):
    (player.folder / 'empty').touch()
    assert_verdict(player(MOUNTS=mounts), player, NOT_DETERMINED, 'not determined', 'list of mounts')
    assert player.uses() == {}


@pytest.mark.parametrize('name', ['size', 'dev'])
def test_disk_that_vanishes_during_the_check(player, name):
    (player.disk / name).unlink()
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'simdisk0')
    assert player.uses() == {}


def test_player_that_vanishes_during_the_check(player):
    (player.folder / 'sysfs/bus/usb/devices/1-1/idProduct').unlink()
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'USB')
    assert player.uses() == {}


def test_no_disk_yet(player):
    """Linux needs a moment after the cable is plugged in. A disk that is not there cannot be checked for mounts."""
    shutil.rmtree(player.folder / 'sysfs')
    rehearse.make_sysfs(player.folder / 'sysfs', disks=0)
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', 'no disk')
    assert player.uses() == {}


def test_unknown_usb_id(player):
    shutil.rmtree(player.folder / 'sysfs')
    rehearse.make_sysfs(player.folder / 'sysfs', product_id='1234')
    assert_verdict(player(), player, NOT_DETERMINED, 'not determined', '10d6:1234')
    assert player.uses() == {}


def test_without_the_usb_tool_the_check_does_not_start(player):
    (player.folder / 'actions_dump').unlink()
    done = player()
    assert done.returncode == 1 and 'actions_dump' in done.stderr
    assert player.report == ''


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


@pytest.mark.parametrize('script', ['check_player.sh', 'dump_spi.sh'])
def test_the_script_has_no_way_to_write(script):
    text = (simulator.PAYLOAD / 'host' / script).read_text()
    assert not re.search(r'spiwrite|write_sector|write_flash|UNPROT|ALLOW_ANY', text)
