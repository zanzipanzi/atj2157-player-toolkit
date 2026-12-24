#!/usr/bin/env python3
"""Replace one file of the same size inside the LFI of a descrambled flash image and fix the checksums.

The LFI layout and its three checksums (file, directory, head) are described in lfi_tool.py.

usage: lfi_replace.py <plain_image> <lfi_offset> <NAME.EXT> <new_file> <out_image>
Prints the 4 KiB flash sectors that changed, in the order in which they should be written.
On the tested player lfi_offset is 0x11400 (`lfi_tool.py find` shows it).
"""
import struct
import sys
from pathlib import Path

from lfi_tool import MAGIC, sum16, sum32, u32, validate

SECTOR = 4096


def name83(name):
    base, _, ext = name.upper().partition('.')
    return (base.ljust(8) + ext.ljust(3)).encode('ascii')


def replace_file(image, lfi, name, new):
    """Return the image with file `name` replaced; raise ValueError if that is not possible."""
    if image[lfi:lfi + 4] != MAGIC:
        raise ValueError('no LFI at %#x' % lfi)
    img, want = bytearray(image), name83(name)
    for entry in range(lfi + 0x200, lfi + 0x2000, 0x20):
        if img[entry:entry + 11] == want:
            break
    else:
        raise ValueError('file %s not found in the LFI directory' % name)
    offset, length = lfi + (u32(img, entry + 0x10) << 9), u32(img, entry + 0x14)
    if length != len(new):
        raise ValueError('size mismatch: the LFI has %d bytes, the new file %d' % (length, len(new)))
    img[offset:offset + length] = new
    struct.pack_into('<I', img, entry + 0x1C, sum32(img, offset, length))      # 1. the file
    struct.pack_into('<I', img, lfi + 0x10, sum32(img, lfi + 0x200, 0x1E00))   # 2. the directory (holds 1)
    struct.pack_into('<H', img, lfi + 0x1FE, sum16(img, lfi, 0x1FE))           # 3. the head (holds 2)
    return bytes(img)


def changed_sectors(before, after):
    return [o for o in range(0, len(before), SECTOR) if before[o:o + SECTOR] != after[o:o + SECTOR]]


def write_order(sectors, lfi):
    """Data first, the sector with the LFI head and its checksums last."""
    head = lfi - lfi % SECTOR
    return [s for s in sectors if s != head] + [s for s in sectors if s == head]


def main():
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__)
        return
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    before, lfi = Path(sys.argv[1]).read_bytes(), int(sys.argv[2], 0)
    if not validate(before, lfi, verbose=False):
        sys.exit('error: the checksums of the input image are wrong; is it descrambled?')
    try:
        after = replace_file(before, lfi, sys.argv[3], Path(sys.argv[4]).read_bytes())
    except ValueError as exc:
        sys.exit('error: %s' % exc)
    if not validate(after, lfi, verbose=False):
        sys.exit('error: the checksums of the result are wrong, nothing written')
    Path(sys.argv[5]).write_bytes(after)
    sectors = changed_sectors(before, after)
    print('all checksums OK; changed 4 KiB sectors: %d' % len(sectors))
    print('for apply_font_fix.sh: SECTORS="%s"' % ' '.join('0x%X' % s for s in write_order(sectors, lfi)))


if __name__ == '__main__':
    main()
