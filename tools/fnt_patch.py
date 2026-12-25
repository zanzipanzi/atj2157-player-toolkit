#!/usr/bin/env python3
"""Patch NEW_M.FNT (vendor font of this ATJ2157 player) with narrow Cyrillic from a donor UNICODE.FON.

NEW_M.FNT layout (reversed 2026-10-07 from this unit's dump):
  header 0x2810 bytes ("FNT\\x05", sparse index, not needed here), then 33-byte glyph records
  sorted by Unicode code point (only code points present in the font). Record = 32 bytes of
  16 rows (ceil(w/8) bytes each, MSB = left) + 1 width byte.
  Verified by rendering: record 222 = U+0401 'Ё', 223..254 = U+0410..U+042F, 255..286 =
  U+0430..U+044F, 287 = U+0451 'ё', 288 = U+2014 '—', then ‖ ‘ ’ “ ” … ‰ ...

The patch replaces those 66 Cyrillic records in place (same size, same order) with the donor's
records for the same code points, crops the four quote records ‘ ’ “ ” (290..293) and replaces the
em dash, the ellipsis and № (288, 294, 302) with 10 px pictures drawn for this project. Cropping
does not help those three: in the vendor font their pictures fill the 14 px cell.

usage: fnt_patch.py <NEW_M.FNT> <donor UNICODE.FON> <out.FNT>
"""
import sys
from pathlib import Path

from fnt_add_ukr import parse
from font_transplant import REC, crop, pack

DATA = 0x2810
CYRILLIC = [(222, 0x0401)] + [(223 + i, 0x0410 + i) for i in range(32)] + \
           [(255 + i, 0x0430 + i) for i in range(32)] + [(287, 0x0451)]
# records right after 'ё': — ‖ ‘ ’ “ ” …  (crop the quotes)
CROP_RECORDS = [290, 291, 292, 293]
# (record, code point, {row: picture}). The hyphen of this font is 6 px wide, so the dash stays longer than it.
REDRAWN = [
    (288, 0x2014, {7: '#########.'}),
    (294, 0x2026, {6: '##.##.##..',
                   7: '##.##.##..'}),
    (302, 0x2116, {4: '#...#.....',
                   5: '##..#..#..',
                   6: '##..#.#.#.',
                   7: '#.#.#.#.#.',
                   8: '#.#.#..#..',
                   9: '#..##.....',
                   10: '#..##.###.',
                   11: '#...#.....',
                   12: '#...#.....'}),
]
EXPECTED_SIZE = 267776


def drawn(picture):
    """{row: '##..'} -> a 33-byte glyph record."""
    width = len(next(iter(picture.values())))
    return pack(width, [int(picture.get(y, '.' * width).replace('.', '0').replace('#', '1'), 2) for y in range(16)])


def patch(original, donor):
    """Return the font with narrow Cyrillic; raise ValueError for any file that does not look like the tested one."""
    fnt = bytearray(original)
    if len(fnt) != EXPECTED_SIZE or fnt[:4] != b'FNT\x05':
        raise ValueError('unexpected NEW_M.FNT (size %d, magic %r)' % (len(fnt), bytes(fnt[:4])))
    if len(donor) != 65536 * REC:
        raise ValueError('donor must be a 65536 x 33 UNICODE.FON')
    for idx, cp in CYRILLIC:
        old = fnt[DATA + idx * REC:DATA + (idx + 1) * REC]
        if old[32] != 14:
            raise ValueError('record %d (U+%04X) has width %d, expected the vendor 14: layout mismatch' % (idx, cp, old[32]))
        new = donor[cp * REC:(cp + 1) * REC]
        if not any(new[:32]) or not 1 <= new[32] <= 16:
            raise ValueError('the donor has no glyph for U+%04X' % cp)
        fnt[DATA + idx * REC:DATA + (idx + 1) * REC] = new
    for idx in CROP_RECORDS:
        o = DATA + idx * REC
        fnt[o:o + REC] = crop(bytes(fnt[o:o + REC]))
    order = sorted(parse(original))
    for idx, cp, picture in REDRAWN:
        if order[idx] != cp:
            raise ValueError('record %d is U+%04X, expected U+%04X: layout mismatch' % (idx, order[idx], cp))
        fnt[DATA + idx * REC:DATA + (idx + 1) * REC] = drawn(picture)
    return bytes(fnt)


def main():
    if sys.argv[1:2] in (['-h'], ['--help']):
        print(__doc__)
        return
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try:
        out = patch(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes())
    except ValueError as exc:
        sys.exit('error: %s' % exc)
    Path(sys.argv[3]).write_bytes(out)
    print('patched %d Cyrillic records, cropped %d and redrew %d punctuation records'
          % (len(CYRILLIC), len(CROP_RECORDS), len(REDRAWN)))


if __name__ == '__main__':
    main()
