#!/usr/bin/env python3
"""Add Ukrainian letters (Є І Ї Ґ є і ї ґ) to NEW_M.FNT without changing the file size.

NEW_M.FNT index (reversed 2026-10-07, verified on Cyrillic):
  0x10 byte header, then 1024 entries of 10 bytes (one per 64 code points, entry k covers
  U+[k*64 .. k*64+63]): u16 LE base (number of glyph records before this block) + u64 LE bitmap
  (bit i = code k*64+i is present). Glyph record index of a present code = base + popcount(bitmap
  bits below it). Records start at 0x2810, 33 bytes each (32 B bitmap rows, 1 B width), sorted by code.

Adding records would grow the file and shift every later file in the LFI, so instead this removes
8 rarely used code points (small Roman numerals) and puts the 8 Ukrainian letters in their place;
the sorted record array is rebuilt, the index recomputed, the size stays identical.

usage: fnt_add_ukr.py <in.FNT> <donor UNICODE.FON> <out.FNT>
"""
import struct
import sys
from pathlib import Path

from font_transplant import REC

HDR = 0x10
NBLK = 1024
DATA = HDR + NBLK * 10          # 0x2810
UKR = [0x0404, 0x0406, 0x0407, 0x0490, 0x0454, 0x0456, 0x0457, 0x0491]
DROP_CANDIDATES = [0x2179, 0x2178, 0x2177, 0x2176, 0x2175, 0x2174, 0x2173, 0x2172, 0x2171, 0x2170]


def parse(fnt):
    """Return {code point: 33-byte record}; raise ValueError if the index does not fit the model."""
    codes = []
    for k in range(NBLK):
        base, bitmap = struct.unpack_from('<HQ', fnt, HDR + k * 10)
        if base != len(codes):
            raise ValueError('index block %d: base is %d, expected %d' % (k, base, len(codes)))
        codes += [k * 64 + i for i in range(64) if bitmap >> i & 1]
    if DATA + len(codes) * REC > len(fnt):
        raise ValueError('the index lists %d glyphs, the file is too short for them' % len(codes))
    return {c: bytes(fnt[DATA + j * REC:DATA + (j + 1) * REC]) for j, c in enumerate(codes)}


def build(head16, recs, trailer=b''):
    """The inverse of parse(): sort the records by code point and recompute the index."""
    codes = sorted(recs)
    out = bytearray(head16)
    run, ci = 0, 0
    for k in range(NBLK):
        bm = 0
        start = run
        while ci < len(codes) and codes[ci] // 64 == k:
            bm |= 1 << (codes[ci] % 64)
            ci += 1
            run += 1
        out += struct.pack('<HQ', start, bm)
    for c in codes:
        out += recs[c]
    return bytes(out) + trailer


def add_ukrainian(fnt, donor):
    """Return (new font of the same size, removed code points)."""
    recs = parse(fnt)
    trailer = fnt[DATA + len(recs) * REC:]              # bytes after the last glyph record, kept verbatim
    if build(fnt[:HDR], recs, trailer) != fnt:
        raise ValueError('taking the font apart and rebuilding it changed it: the format model is wrong')
    dropped = [c for c in DROP_CANDIDATES if c in recs][:len(UKR)]
    if len(dropped) < len(UKR):
        raise ValueError('not enough removable code points in the font: %s' % dropped)
    for c in dropped:
        del recs[c]
    for c in UKR:
        if c in recs:
            raise ValueError('U+%04X is already in the font' % c)
        rec = donor[c * REC:(c + 1) * REC]
        if not any(rec[:32]) or not 1 <= rec[32] <= 16:
            raise ValueError('the donor has no glyph for U+%04X' % c)
        recs[c] = rec
    return build(fnt[:HDR], recs, trailer), dropped


def main():
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__)
        return
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    fnt, donor = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes()
    try:
        out, dropped = add_ukrainian(fnt, donor)
    except ValueError as exc:
        sys.exit('error: %s' % exc)
    if len(out) != len(fnt):
        sys.exit('error: the size changed, nothing written')
    Path(sys.argv[3]).write_bytes(out)
    print('removed %s' % ['U+%04X' % c for c in dropped])
    print('added   %s' % ['U+%04X' % c for c in UKR])
    print('wrote %s (%d bytes, same size)' % (sys.argv[3], len(out)))


if __name__ == '__main__':
    main()
