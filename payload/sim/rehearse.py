#!/usr/bin/env python3
"""Prepare a folder where the whole font experiment can be rehearsed without a player.

It creates a SYNTHETIC 4 MiB flash image with the same layout as the tested player (LFI at 0x11400, 81 files,
NEW_M.FNT at 0xE9C00, settings above 0x3E0000) and no vendor data: the "letters" are generated boxes. Next to it
go the host scripts, the payloads built from payload/ and an `actions_dump` that talks to player_sim.py.

It also makes sim_sysfs, sim_mounts and sim.env: with `. ./sim.env` the script check_player.sh reads the simulated USB device.

usage: make -C payload && pip install unicorn
       python payload/sim/rehearse.py <new_folder>
Then follow docs/reproduce.md from experiment 2; run the commands inside that folder, without sudo.
"""
import hashlib
import random
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE.parent
TOOLS = PAYLOAD.parent / 'tools'
sys.path.insert(0, str(TOOLS))
import fnt_add_ukr  # noqa: E402
import spi_scrambler  # noqa: E402
from font_transplant import FONT_SIZE, REC, pack  # noqa: E402
from lfi_tool import MAGIC, sum16, sum32  # noqa: E402

LFI, LFI_END = 0x11400, 0x3D8600
FONT_OFFSET, FONT_SIZE_BYTES, FONT_ENTRY, FILES = 0xD8800, 267776, 40, 81
GLYPHS = 7791
FILLS_THE_CELL = (0x2014, 0x2026, 0x2116)               # dash, ellipsis, numero: cropping cannot narrow them


def box(code, width):
    """A recognisable glyph: a frame whose filling depends on the code point."""
    rows = [0] * 16
    for y in range(4, 14):
        rows[y] = (code * (y + 3) & ((1 << (width - 2)) - 1) | 1) << 1
    return pack(width, rows)


def full_box():
    """One blank column on each side of the 14 px cell, so crop() has nothing to remove."""
    return pack(14, [0x1FFE if 4 <= y < 14 else 0 for y in range(16)])


def font_codes():
    """7791 code points in the order found in the real font around the letters (record 222 = U+0401 and so on)."""
    low = list(range(0x20, 0x20 + 222))
    cyrillic = [0x401] + list(range(0x410, 0x450)) + [0x451]
    middle = [0x2014, 0x2016, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2030, 0x2032, 0x2033, 0x203B, 0x207F, 0x20A7,
              0x2103, 0x2116]
    roman = list(range(0x2160, 0x216C)) + list(range(0x2170, 0x217A))
    codes = low + cyrillic + middle + roman
    return codes + list(range(0x4E00, 0x4E00 + GLYPHS - len(codes)))


def make_font():
    """NEW_M.FNT look-alike: the real header, index and record format, 14 px cells, generated pictures."""
    header = b'FNT\x05' + bytes([14, 16, 0x10, 0, 1, 1]) + struct.pack('<HHH', REC, fnt_add_ukr.DATA, 1024)
    font = fnt_add_ukr.build(header, {code: full_box() if code in FILLS_THE_CELL else box(code, 14)
                                      for code in font_codes()})
    return font + bytes(FONT_SIZE_BYTES - len(font))


def make_donor():
    """UNICODE.FON look-alike with narrow Cyrillic (5..12 px)."""
    donor = bytearray(FONT_SIZE)
    for code in range(0x400, 0x500):
        donor[code * REC:(code + 1) * REC] = box(code, 5 + code % 8)
    return bytes(donor)


def make_flash(font):
    """Plaintext image: boot area, LFI with valid checksums, erased gap, settings area."""
    rng = random.Random(2157)
    img = bytearray(b'\xff' * (4 * 1024 * 1024))
    img[:LFI] = rng.randbytes(LFI)
    img[LFI:LFI + 0x2000] = bytes(0x2000)
    img[LFI:LFI + 4] = MAGIC
    img[LFI + 4:LFI + 11] = b'1.101.5'                   # not the real string: this is not the real firmware
    after_font = FONT_OFFSET + FONT_SIZE_BYTES
    small = [(0x2000 + 512 * i, 512) for i in range(FONT_ENTRY)]
    small[-1] = (small[-1][0], FONT_OFFSET - small[-1][0])
    tail = [(after_font + 512 * i, 512) for i in range(FILES - FONT_ENTRY - 1)]
    tail[-1] = (tail[-1][0], LFI_END - LFI - tail[-1][0])
    for i, (offset, length) in enumerate(small + [(FONT_OFFSET, FONT_SIZE_BYTES)] + tail):
        name = b'NEW_M   FNT' if i == FONT_ENTRY else b'DEMO%04dBIN' % i
        data = font if i == FONT_ENTRY else (rng.randbytes(256) + bytes(256)) * (length // 512)
        img[LFI + offset:LFI + offset + length] = data
        struct.pack_into('<11s5xIII', img, LFI + 0x200 + 32 * i, name, offset >> 9, length, 0)
        struct.pack_into('<I', img, LFI + 0x200 + 32 * i + 0x1C, sum32(data, 0, length))
    struct.pack_into('<I', img, LFI + 0x10, sum32(img, LFI + 0x200, 0x1E00))
    struct.pack_into('<H', img, LFI + 0x1FE, sum16(img, LFI, 0x1FE))
    return bytes(img)


def scramble(plain):
    """Raw image of a plaintext one. Erased blocks stay FF, as on the real flash (nobody wrote them)."""
    raw = bytearray(spi_scrambler.transform(plain, decode=False))
    for o in range(0, len(plain), 512):
        if plain[o:o + 512] == b'\xff' * 512:
            raw[o:o + 512] = b'\xff' * 512
    return bytes(raw)


def make_command(folder):
    """An `actions_dump` that talks to the simulated player in folder/sim_player."""
    command = folder / 'actions_dump'
    command.write_text('#!/bin/sh\n# simulated player, see payload/sim/player_sim.py\n'
                       'SIM_DIR="${SIM_DIR:-sim_player}" exec "%s" "%s" "$@"\n' % (sys.executable, HERE / 'player_sim.py'))
    command.chmod(0o755)


def make_sysfs(root, product_id='1101', disks=1, port='1-1'):
    """The part of /sys that check_player.sh reads: one USB device and the disks behind it."""
    device = root / 'bus/usb/devices' / port
    device.mkdir(parents=True)
    for name, text in (('idVendor', '10d6'), ('idProduct', product_id), ('bcdDevice', '0100'),
                       ('manufacturer', 'SIMULATED'), ('product', 'USB disk')):
        (device / name).write_text(text + '\n')
    for lun in range(disks if product_id == '1101' else 0):
        disk = device / ('%s:1.0/host0/target0:0:0/0:0:0:%d/block/simdisk%d' % (port, lun, lun))
        disk.mkdir(parents=True)
        (disk / 'size').write_text('7744512\n')
        (disk / 'dev').write_text('8:%d\n' % (16 + 16 * lun))


def prepare(folder):
    folder.mkdir(parents=True)
    raw = scramble(make_flash(make_font()))
    (folder / 'factory_raw.bin').write_bytes(raw)
    (folder / 'donor.FON').write_bytes(make_donor())
    for name in ('spiid', 'spistat', 'spiread', 'spiwrite'):
        shutil.copy(PAYLOAD / (name + '.bin'), folder)
    for script in (PAYLOAD / 'host').glob('*.sh'):
        shutil.copy(script, folder)
    (folder / 'adfus.bin').write_bytes(b'the simulator does not need it')
    make_command(folder)
    subprocess.run(['./actions_dump', 'new', 'factory_raw.bin'], cwd=folder, check=True)
    make_sysfs(folder / 'sim_sysfs')
    rom_sha256 = hashlib.sha256((folder / 'sim_player/rom.bin').read_bytes()).hexdigest()
    (folder / 'sim_mounts').write_text('22 1 259:2 / / rw - ext4 /dev/root rw\n')
    (folder / 'sim.env').write_text('export SYSFS=sim_sysfs MOUNTS=sim_mounts SIM_ROM_SHA256=%s\n' % rom_sha256)


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        return 0 if sys.argv[1:] in (['-h'], ['--help']) else 2
    folder = Path(sys.argv[1])
    if folder.exists():
        sys.exit('%s already exists, choose a new folder' % folder)
    if not (PAYLOAD / 'spiwrite.bin').exists():
        sys.exit('build the payloads first: make -C payload')
    prepare(folder)
    print('simulated player ready in %s (synthetic data, no vendor firmware)' % folder)
    return 0


if __name__ == '__main__':
    sys.exit(main())
