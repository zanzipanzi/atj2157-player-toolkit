#!/usr/bin/env python3
"""Draw the charts of the technical notes: docs/img/chart_*.light.svg and chart_*.dark.svg.

usage: make_charts.py            (no arguments, no packages, no dumps)

The numbers come from the constants below, which are also in docs/technical-notes.md, and from the CSV files in
docs/charts/data, which measure.py computed from the dumps of player 1. The same pictures serve three languages, so
they contain only numbers, addresses and units. The captions in the notes explain them.
"""
import csv
import sys
from pathlib import Path

from drawing import bar, column, document, hatch, line, polyline, rect, text

HERE = Path(__file__).resolve().parent
DATA = HERE / 'data'
IMG = HERE.parent / 'img'
WIDTH = 880
KIB, MIB = 1 << 10, 1 << 20

# ink, muted and grid are the text and border colors of GitHub, the backgrounds there are #ffffff and #0d1117
THEMES = {
    'light': dict(ink='#1f2328', muted='#59636e', grid='#d1d9e0', neutral='#8c959f', blue='#257de0', orange='#f47230',
                  violet='#6a4ce2', magenta='#ee7fac', yellow='#f2a600', on_color='#1f2328'),
    'dark': dict(ink='#e6edf3', muted='#9198a1', grid='#3d444d', neutral='#6e7681', blue='#338ced', orange='#e76624',
                 violet='#9887ef', magenta='#e24d8b', yellow='#d28e05', on_color='#0d1117'),
}

RAM_START, RAM_END = 0x100000, 0x138000
RAM_REGIONS = [                                         # start, size, color
    (0x100000, 0x1000, 'blue'),                         # 1 ROM tables and config words
    (0x101000, 0x400, 'blue'),                          # 2 MBREC
    (0x10E900, 0x7000, 'blue'),                         # 3 BREC: 56 sectors
    (0x118000, 1012, 'orange'),                         # 4 adfus.bin
    (0x11A000, 0x2000, 'neutral'),                      # 5 NAND buffer of adfus, unused
    (0x11E000, 1120, 'orange'),                         # 6 payload, the largest is spiwrite.bin
    (0x120000, 0x1C, 'orange'),                         # 7 ARGS and RESULT
    (0x120100, 0x4000, 'orange'),                       # 8 DATA
    (0x121000, 0x1000, 'orange'),                       # 9 SRC
]
FLASH_SIZE, FLASH_FREE = 4 * MIB, 0x3E0000              # SR1 = 0x08, SR2 = 0x40 protect everything below FLASH_FREE
SECTOR = 0x1000
FLASH_MAP = [                                           # first sector of the region, number in the legend
    (0x000000, 1), (0x011000, 6), (0x012000, 2), (0x0E9000, 7), (0x0EB000, 3), (0x0EE000, 6), (0x0EF000, 3),
    (0x12C000, 2), (0x3D9000, 4), (0x3E0000, 5),
]
FLASH_COLORS = {1: 'violet', 2: 'neutral', 3: 'blue', 4: 'grid', 5: 'yellow', 6: 'orange', 7: 'magenta'}
LETTERS_PER_LINE = [(1, 9, 'neutral'), (2, 19, 'blue')]
PROVES_NOTHING = 3                                      # the last models in scrambler_models.csv


def read_csv(name):
    with open(DATA / name, encoding='utf-8', newline='') as file:
        return list(csv.reader(file))[1:]


def size_label(size):
    return '%d KiB' % (size // KIB) if size % KIB == 0 else '%d B' % size


def grouped(n):
    return '{:,}'.format(n).replace(',', ' ')


def legend(x, y, items, t):
    """Color swatches with their numbers, 56 px apart."""
    shapes = []
    for i, (label, color) in enumerate(items):
        shapes += [rect(x + 56 * i, y - 10, 12, 12, t[color], rx=2), text(x + 56 * i + 18, y, str(label), t['ink'])]
    return shapes


def ticks(labels, base, top, t):
    """Vertical grid lines with a label under each one. labels: [(x, label)]"""
    return [shape for x, label in labels
            for shape in (line(x, top, x, base, t['grid']), text(x, base + 18, label, t['muted'], 12, 'middle'))]


def sram(t):
    left, right, top, step = 140, 840, 12, 28
    base = top + step * len(RAM_REGIONS)

    def x(addr):
        return left + (right - left) * (addr - RAM_START) / (RAM_END - RAM_START)

    shapes = ticks([(x(a), '0x%X' % a) for a in range(RAM_START, RAM_END + 1, 0x8000)], base, top, t)
    for i, (start, size, color) in enumerate(RAM_REGIONS):
        y, length = top + step * i + 6, max(x(start + size) - x(start), 3)
        shapes += [text(16, y + 13, str(i + 1), t['ink'], weight='bold'), text(38, y + 13, '0x%X' % start, t['muted']),
                   bar(x(start), y, length, 16, t[color]),
                   text(x(start) + length + 6, y + 13, size_label(size), t['ink'], 12)]
    return WIDTH, base + 30, 'RAM map', shapes


def entropy(t):
    left, right, top, base = 50, 860, 40, 230
    rows = read_csv('entropy.csv')

    def y(bits):
        return base - (base - top) * bits / 8

    shapes = [text(left - 34, 22, 'bit/B', t['muted'], 12), *legend(left + 20, 22, [(1, 'orange'), (2, 'blue')], t)]
    for bits in range(0, 9, 2):
        shapes += [line(left, y(bits), right, y(bits), t['grid']), text(left - 8, y(bits) + 4, str(bits), t['muted'], 12, 'end')]
    for half in range(9):
        shapes.append(text(left + (right - left) * half / 8, base + 18, '%g' % (half / 2), t['muted'], 12, 'middle'))
    shapes.append(text(right, base + 36, 'MiB', t['muted'], 12, 'end'))
    for color, col in (('orange', 1), ('blue', 2)):
        shapes.append(polyline([(left + (right - left) * int(row[0], 0) / FLASH_SIZE, y(float(row[col]))) for row in rows],
                               t[color]))
    return WIDTH, base + 44, 'Entropy of the flash', shapes


def models(t):
    left, right, top, step = 130, 610, 8, 32
    rows = read_csv('scrambler_models.csv')
    base = top + step * len(rows)
    shapes = ticks([(left + (right - left) * p / 100, '%d %%' % p) for p in range(0, 101, 25)], base, top, t)
    for i, (context, percent, contexts, samples) in enumerate(rows):
        y, length = top + step * i + 7, (right - left) * float(percent) / 100
        color = 'neutral' if i >= len(rows) - PROVES_NOTHING else 'blue'
        shapes += [text(left - 10, y + 13, context, t['ink'], anchor='end'), bar(left, y, length, 18, t[color]),
                   text(left + length + 6, y + 13, percent + ' %', t['ink'], 12),
                   text(WIDTH - 12, y + 13, '%s / %s' % (grouped(int(contexts)), grouped(int(samples))), t['muted'], 12, 'end')]
    return WIDTH, base + 28, 'Rejected scrambler models', shapes


def stream(t):
    left, half, height = 60, 230, 34

    def block(column_, y, label, color, fill=None):
        x = left + (half + 2) * column_
        return [rect(x, y, half, height, fill or t[color], rx=4, **({} if fill else {'fill_opacity': 0.25})),
                text(x + half / 2, y + 22, label, t['ink'], 13, 'middle')]

    def input_row(y, name):
        return [text(16, y + 22, name, t['ink'], 15, weight='bold'),
                *block(0, y, 'A, 256 B', 'neutral'), *block(1, y, 'B, 256 B', 'neutral')]

    result_x = left + 2 * half + 30
    shapes = [hatch('dropped', t['grid']), *input_row(10, 'I'), *block(0, 54, '1: A', 'blue'), *block(1, 54, '2: B', 'orange'),
              text(result_x, 76, '\u2260 254..256', t['ink'], 14, weight='bold'),
              *input_row(120, 'II'), *block(0, 164, '1: A', 'blue'), *block(0, 208, '2: A', None, 'url(#dropped)'),
              *block(1, 208, '2: B', 'blue'), text(result_x, 230, '\u2260 0', t['ink'], 14, weight='bold')]
    return WIDTH, 254, 'Two ways to write 512 bytes', shapes


def protection(t):
    left, right, base = 30, 840, 92
    border = left + (right - left) * FLASH_FREE / FLASH_SIZE
    shapes = [text(left, 18, 'SR1 = 0x08, SR2 = 0x40', t['muted']),
              *ticks([(left + (right - left) * i / 4, '%d MiB' % i) for i in range(5)], base, 36, t),
              rect(left, 48, border - left - 2, 28, t['blue'], rx=2), rect(border, 48, right - border, 28, t['orange'], rx=2),
              text((left + border) / 2, 67, '1', t['on_color'], 15, 'middle', 'bold'),
              text((right + border) / 2, 67, '2', t['on_color'], 15, 'middle', 'bold'),
              text(right, 30, size_label(FLASH_SIZE - FLASH_FREE), t['ink'], 12, 'end')]
    return WIDTH, base + 28, 'Write protection', shapes


def sector_kinds():
    """The legend number of each of the 1024 sectors."""
    ends = [start for start, _ in FLASH_MAP[1:]] + [FLASH_SIZE]
    return [kind for (start, kind), end in zip(FLASH_MAP, ends) for _ in range(start, end, SECTOR)]


def flash_map(t):
    left, top, pitch_x, pitch_y, per_row = 72, 10, 12.5, 18, 64
    kinds = sector_kinds()
    rows = len(kinds) // per_row
    shapes = [text(left - 8, top + pitch_y * r + 12, '0x%06X' % (r * per_row * SECTOR), t['muted'], 11, 'end')
              for r in range(rows)]
    for i, kind in enumerate(kinds):
        x, y = left + pitch_x * (i % per_row), top + pitch_y * (i // per_row)
        shapes.append(rect(x, y, pitch_x - 2, pitch_y - 2, t[FLASH_COLORS[kind]]))
        if kind in (6, 7):
            shapes.append(text(x + pitch_x / 2 - 1, y + 12, str(kind), t['on_color'], 11, 'middle', 'bold'))
    bottom = top + pitch_y * rows
    return WIDTH, bottom + 32, 'Flash map', shapes + legend(left, bottom + 20, FLASH_COLORS.items(), t)


def lfi_sizes(t):
    left, right, top, step = 130, 800, 8, 24
    rows = [(name, int(size)) for name, size in read_csv('lfi_sizes.csv')]
    base = top + step * len(rows)
    scale = (right - left) / (300 * KIB)
    shapes = ticks([(left + scale * KIB * k, '%d KiB' % k) for k in range(0, 301, 50)], base, top, t)
    for i, (name, size) in enumerate(rows):
        y = top + step * i + 4
        shapes += [text(left - 10, y + 13, name, t['ink'], anchor='end'),
                   bar(left, y, scale * size, 16, t['blue' if name == 'NEW_M.FNT' else 'neutral']),
                   text(left + scale * size + 6, y + 13, '%.0f' % (size / KIB), t['ink'], 12)]
    return WIDTH, base + 28, 'Largest firmware files', shapes


def glyph_widths(t):
    left, top, pitch, scale, height, per_row = 14, 40, 39, 2.5, 34, 22
    shapes = legend(left, 20, [(1, 'neutral'), (2, 'blue')], t)
    rows = read_csv('glyph_widths.csv')
    for i, (code, before, after) in enumerate(rows):
        x, y = left + pitch * (i % per_row), top + (height + 6) * (i // per_row)
        shapes += [rect(x, y, scale * int(before), height, t['neutral'], fill_opacity=0.3),
                   rect(x, y, scale * int(after), height, t['blue'], fill_opacity=0.55),
                   text(x + scale * int(after) / 2, y + 22, chr(int(code[2:], 16)), t['ink'], 14, 'middle')]
    return WIDTH, top + (height + 6) * (len(rows) // per_row) + 6, 'Glyph widths before and after', shapes


def width_hist(t):
    left, base, step, scale = 40, 220, 56, 2.6
    rows = read_csv('glyph_widths.csv')
    if not all(5 <= int(width) < 15 for row in rows for width in row[1:]):
        raise ValueError('glyph_widths.csv has a width outside 5..14 px, the histogram has no column for it')
    shapes = [*legend(left, 20, [(1, 'neutral'), (2, 'blue')], t), line(left, base, left + 10 * step, base, t['grid'])]
    for i, px in enumerate(range(5, 15)):
        shapes.append(text(left + step * (i + 0.5), base + 18, '%d px' % px, t['muted'], 12, 'middle'))
        for color, col in (('neutral', 1), ('blue', 2)):
            count = sum(int(row[col]) == px for row in rows)
            if count:
                shapes += [column(left + step * (i + 0.5) - 12, base, 24, scale * count, t[color]),
                           text(left + step * (i + 0.5), base - scale * count - 6, str(count), t['ink'], 12, 'middle')]
    return 640, base + 30, 'Distribution of glyph widths', shapes


def letters(t):
    left, scale = 40, 26
    shapes = [line(left, 8, left, 76, t['grid'])]
    for i, (label, count, color) in enumerate(LETTERS_PER_LINE):
        y = 14 + 32 * i
        shapes += [text(left - 12, y + 17, str(label), t['ink'], weight='bold', anchor='end'),
                   bar(left, y, scale * count, 24, t[color]),
                   text(left + scale * count + 8, y + 17, str(count), t['ink'], 14)]
    return 640, 84, 'Letters in one line', shapes


CHARTS = {f.__name__: f for f in (sram, entropy, models, stream, protection, flash_map, lfi_sizes, glyph_widths, width_hist,
                                  letters)}


def draw(name, theme):
    return document(*CHARTS[name](THEMES[theme]))


def main():
    if len(sys.argv) > 1:
        print(__doc__)
        return 0 if sys.argv[1] in ('-h', '--help') else 2
    for name in CHARTS:
        for theme in THEMES:
            (IMG / ('chart_%s.%s.svg' % (name, theme))).write_text(draw(name, theme), encoding='utf-8', newline='\n')
    print('%d charts in %d themes written to %s' % (len(CHARTS), len(THEMES), IMG))
    return 0


if __name__ == '__main__':
    sys.exit(main())
