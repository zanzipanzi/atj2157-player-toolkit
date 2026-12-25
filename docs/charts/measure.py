#!/usr/bin/env python3
"""Compute the data files of the charts from your own flash dumps. You need this only to check or replace the numbers.

The dumps are vendor firmware and stay on your computer. The data files hold only what is computed here: entropy of
16 KiB blocks, sizes of the largest files, glyph widths and counts for the rejected scrambler models.

usage: measure.py --raw dump_raw.bin --plain dump_plain.bin --after plain_with_new_font.bin [--out docs/charts/data]

It takes about 15 seconds, almost all of it for the scrambler models.
"""
import argparse
import csv
import math
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / 'tools'))
import fnt_add_ukr  # noqa: E402
import lfi_tool  # noqa: E402

BLOCK = 512                 # the scrambler restarts at every block
ENTROPY_BLOCK = 0x4000
LARGEST = 16
RUSSIAN = [0x401, *range(0x410, 0x450), 0x451]
SHORT_SAMPLE = 3000         # blocks used in October for the model C[i-1..i-3]

# name -> (first byte with a full context, context from the byte index, the key and the ciphertext, blocks or None for all)
MODELS = {
    'i': (0, lambda i, key, raw: i, None),
    'K[i-1], C[i-1]': (1, lambda i, key, raw: (key[i - 1], raw[i - 1]), None),
    'K[i-1], K[i-2]': (2, lambda i, key, raw: (key[i - 1], key[i - 2]), None),
    'C[i-1..i-3]': (3, lambda i, key, raw: raw[i - 3:i], SHORT_SAMPLE),
    'C[i-1..i-4]': (4, lambda i, key, raw: raw[i - 4:i], None),
    'C[i-1..i-6]': (6, lambda i, key, raw: raw[i - 6:i], None),
}


def entropy(data):
    """Bits per byte."""
    return sum(n / len(data) * math.log2(len(data) / n) for n in Counter(data).values())


def entropy_rows(raw, plain):
    return [('0x%X' % o, *('%.2f' % entropy(dump[o:o + ENTROPY_BLOCK]) for dump in (raw, plain)))
            for o in range(0, len(raw), ENTROPY_BLOCK)]


def files(plain):
    """{name: (offset, size)} of the firmware files."""
    lfi = lfi_tool.find_lfi(plain)[0]
    return {name: (offset, size) for name, offset, size, _ in lfi_tool.entries(plain, lfi)}


def lfi_rows(plain):
    return sorted(((name, size) for name, (_, size) in files(plain).items()), key=lambda row: -row[1])[:LARGEST]


def width_rows(before, after):
    """Cursor advance of the 66 Russian letters: the last byte of a glyph record."""
    fonts = []
    for plain in (before, after):
        offset, size = files(plain)['NEW_M.FNT']
        fonts.append(fnt_add_ukr.parse(plain[offset:offset + size]))
    return [('U+%04X' % code, *(font[code][-1] for font in fonts)) for code in RUSSIAN]


def conflicts(samples):
    """(samples whose key differs from the first one seen in the same context, distinct contexts, samples)."""
    first, differ, total = {}, 0, 0
    for context, key in samples:
        differ += first.setdefault(context, key) != key
        total += 1
    return differ, len(first), total


def model_rows(raw, plain):
    """Test every rejected model on all blocks that are not erased."""
    offsets = [o for o in range(0, len(raw), BLOCK) if raw[o:o + BLOCK] != b'\xff' * BLOCK]

    def samples(start, context, limit):
        for o in offsets[:limit]:
            block = raw[o:o + BLOCK]
            key = bytes(a ^ b for a, b in zip(block, plain[o:o + BLOCK]))
            for i in range(start, BLOCK):
                yield context(i, key, block), key[i]

    rows = []
    for name, model in MODELS.items():
        differ, contexts, total = conflicts(samples(*model))
        rows.append((name, '%.1f' % (100 * differ / total), contexts, total))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--raw', type=Path, required=True)
    parser.add_argument('--plain', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=HERE / 'data')
    args = parser.parse_args(argv)
    raw, plain, after = (path.read_bytes() for path in (args.raw, args.plain, args.after))
    tables = {
        'entropy.csv': (('offset', 'raw', 'descrambled'), entropy_rows(raw, plain)),
        'lfi_sizes.csv': (('file', 'bytes'), lfi_rows(plain)),
        'glyph_widths.csv': (('code', 'before', 'after'), width_rows(plain, after)),
        'scrambler_models.csv': (('context', 'conflicts_percent', 'contexts', 'samples'), model_rows(raw, plain)),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (header, rows) in tables.items():
        with open(args.out / name, 'w', encoding='utf-8', newline='') as file:
            csv.writer(file, lineterminator='\n').writerows([header, *rows])
    return 0


if __name__ == '__main__':
    sys.exit(main())
