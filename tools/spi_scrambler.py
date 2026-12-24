#!/usr/bin/env python3
"""Scramble or descramble an ATJ2157 SPI-flash image offline, without the chip.

The SPI controller of the ATJ2157 scrambles flash data (CTL bit 0x2000 on write, 0x1000 on read). This is an
offline model of that scrambler, recovered from plaintext/raw dumps of one player (firmware "1.101.56",
GD25Q32 flash). It reproduced all three 4 MiB dumps of that unit byte for byte, in both directions.
Other units: (unverified).

Model, per 512-byte block (one flash sector), over GF(2):
  * a 32-bit Fibonacci shift register, shift left, feedback = parity(state & 0x82608EDB); its characteristic
    polynomial is the reciprocal of the CRC-32 polynomial 0x04C11DB7;
  * the register starts at 0x172EA07A at the beginning of every block;
  * for each byte: key = 8 parity taps of the register, raw = plain XOR key, then the register shifts and
    absorbs ONE bit, the parity of plaintext bits 2..5, into register bit 1.
This is one equivalent form of the circuit (the sparsest found), not necessarily its physical wiring.

usage:
  spi_scrambler.py encode <plain_image> <out_raw>     plaintext -> what the chip stores on the flash
  spi_scrambler.py decode <raw_image> <out_plain>     raw flash dump -> plaintext
  spi_scrambler.py check  <raw_image> <plain_image>   compare the model with a pair of your own dumps
"""
import argparse
import sys
from pathlib import Path

BLOCK = 512
M32 = 0xFFFFFFFF
FEEDBACK = 0x82608EDB
INIT = 0x172EA07A
INJECT_BIT = 1
FEED_MASK = 0x3C  # plaintext bits 2..5
KEY_TAPS = (  # key bit q = parity of these register bits
    (0, 5, 10, 15, 20, 25, 31),
    (0, 1, 6, 12, 16, 22, 27),
    (2, 7, 13, 23, 28),
    (3, 8, 14, 24, 29),
    (4, 9, 15, 25, 31),
    (5, 10, 26),
    (5, 12, 28),
    (2, 3, 6, 7, 8, 13, 29),
)
KEY_MASKS = tuple(sum(1 << i for i in taps) for taps in KEY_TAPS)


def parity(x: int) -> int:
    return bin(x).count('1') & 1


def key_byte(state: int) -> int:
    return sum(parity(state & mask) << q for q, mask in enumerate(KEY_MASKS))


def next_state(state: int, plain: int) -> int:
    shifted = ((state << 1) & M32) | parity(state & FEEDBACK)
    return shifted ^ (parity(plain & FEED_MASK) << INJECT_BIT)


def transform_block(data: bytes, decode: bool) -> bytes:
    """One block of at most 512 bytes. decode=True: raw -> plain, False: plain -> raw."""
    if len(data) > BLOCK:
        raise ValueError('a block is at most 512 bytes')
    state, out = INIT, bytearray(len(data))
    for j, value in enumerate(data):
        result = value ^ key_byte(state)
        out[j] = result
        state = next_state(state, result if decode else value)
    return bytes(out)


def transform(data: bytes, decode: bool) -> bytes:
    """A whole image; the scrambler restarts at every 512-byte boundary."""
    done = {}                                          # equal blocks give equal results, compute each once
    out = bytearray()
    for o in range(0, len(data), BLOCK):
        block = data[o:o + BLOCK]
        if block not in done:
            done[block] = transform_block(block, decode)
        out += done[block]
    return bytes(out)


def first_difference(a: bytes, b: bytes):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0],
                                     epilog='Model verified on one unit only; see the module docstring.')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name, a, b in (('encode', 'plain_image', 'out_raw'), ('decode', 'raw_image', 'out_plain'),
                       ('check', 'raw_image', 'plain_image')):
        p = sub.add_parser(name)
        p.add_argument(a, type=Path)
        p.add_argument(b, type=Path)
    args = parser.parse_args(argv)

    if args.cmd == 'check':
        raw, plain = args.raw_image.read_bytes(), args.plain_image.read_bytes()
        bad_dec = first_difference(transform(raw, True), plain)
        bad_enc = first_difference(transform(plain, False), raw)
        if bad_dec is None and bad_enc is None:
            print(f'match: {len(raw)} bytes, descramble(raw) == plain and scramble(plain) == raw')
            return 0
        print(f'MISMATCH: descramble differs at {bad_dec}, scramble differs at {bad_enc}', file=sys.stderr)
        return 1
    src = args.plain_image if args.cmd == 'encode' else args.raw_image
    dst = args.out_raw if args.cmd == 'encode' else args.out_plain
    data = src.read_bytes()
    dst.write_bytes(transform(data, args.cmd == 'decode'))
    print(f'{args.cmd}d {len(data)} bytes -> {dst}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
