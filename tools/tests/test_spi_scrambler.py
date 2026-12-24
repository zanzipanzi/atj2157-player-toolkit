"""Properties of the offline SPI-flash scrambler model (tools/spi_scrambler.py). No dumps needed."""
import random

import pytest

import spi_scrambler as s

# first 16 raw bytes of an all-zero 512-byte block, as found 1492 times in the tested unit's flash
ZERO_BLOCK_RAW_PREFIX = bytes.fromhex('914217dc0c9f1c09f7fc4d8c7cbccac3')


def rand_block(rng, n=s.BLOCK):
    return bytes(rng.randrange(256) for _ in range(n))


def test_zero_block_matches_the_hardware_fingerprint():
    assert s.transform_block(bytes(s.BLOCK), decode=False)[:16] == ZERO_BLOCK_RAW_PREFIX


def test_round_trip_both_directions():
    rng = random.Random(1)
    data = rand_block(rng, 3 * s.BLOCK + 100)
    assert s.transform(s.transform(data, False), True) == data
    assert s.transform(s.transform(data, True), False) == data


def test_restarts_at_every_block():
    rng = random.Random(2)
    a, b = rand_block(rng), rand_block(rng)
    assert s.transform(a + b, False)[s.BLOCK:] == s.transform_block(b, False)


def test_affine_over_gf2():
    rng = random.Random(3)
    x, y, z = (rand_block(rng) for _ in range(3))
    xyz = bytes(p ^ q ^ r for p, q, r in zip(x, y, z))
    lhs = bytes(p ^ q ^ r for p, q, r in zip(*(s.transform_block(v, False) for v in (x, y, z))))
    assert lhs == s.transform_block(xyz, False)


@pytest.mark.parametrize('bit', range(8))
def test_a_flip_changes_only_its_own_and_later_bytes(bit):
    rng = random.Random(4 + bit)
    base = bytearray(rand_block(rng))
    flipped = bytearray(base)
    flipped[100] ^= 1 << bit
    a, b = s.transform_block(bytes(base), False), s.transform_block(bytes(flipped), False)
    assert a[:100] == b[:100]
    assert a[100] ^ b[100] == 1 << bit
    later_changed = a[101:] != b[101:]
    assert later_changed == (2 <= bit <= 5)   # only bits 2..5 feed the register


def test_block_size_limit():
    with pytest.raises(ValueError):
        s.transform_block(bytes(s.BLOCK + 1), False)


def test_check_command(tmp_path):
    rng = random.Random(5)
    plain = rand_block(rng, 2 * s.BLOCK)
    (tmp_path / 'p.bin').write_bytes(plain)
    (tmp_path / 'r.bin').write_bytes(s.transform(plain, False))
    assert s.main(['check', str(tmp_path / 'r.bin'), str(tmp_path / 'p.bin')]) == 0
