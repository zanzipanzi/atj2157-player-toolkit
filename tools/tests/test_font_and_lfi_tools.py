"""The whole firmware edit, from vendor font to new flash image, on synthetic data with the real layout.

The offsets and sector numbers asserted here are the ones recorded on the tested player (docs/technical-notes.md),
so these tests also check that the documentation and the tools agree.
"""
import pytest

import fnt_add_ukr
import fnt_patch
import lfi_replace
import lfi_tool
import rehearse
from font_transplant import REC, crop, unpack

FONT_AT = 0xE9C00


@pytest.fixture(scope='module')
def vendor():
    return rehearse.make_font()


@pytest.fixture(scope='module')
def donor():
    return rehearse.make_donor()


@pytest.fixture(scope='module')
def russian(vendor, donor):
    return fnt_patch.patch(vendor, donor)


@pytest.fixture(scope='module')
def ukrainian(russian, donor):
    return fnt_add_ukr.add_ukrainian(russian, donor)[0]


@pytest.fixture(scope='module')
def flash(vendor):
    return rehearse.make_flash(vendor)


def record(font, index):
    return font[fnt_patch.DATA + index * REC:fnt_patch.DATA + (index + 1) * REC]


def test_font_parse_and_build_are_inverse(vendor):
    records = fnt_add_ukr.parse(vendor)
    assert len(records) == 7791
    trailer = vendor[fnt_add_ukr.DATA + len(records) * REC:]
    assert len(trailer) == 417
    assert fnt_add_ukr.build(vendor[:16], records, trailer) == vendor


def test_record_numbers_match_the_index(vendor):
    order = sorted(fnt_add_ukr.parse(vendor))
    assert all(order[index] == code for index, code in fnt_patch.CYRILLIC)
    assert [order[i] for i in fnt_patch.CROP_RECORDS] == [0x2018, 0x2019, 0x201C, 0x201D]
    assert [(order[i], code) for i, code, _ in fnt_patch.REDRAWN] == [(c, c) for c in (0x2014, 0x2026, 0x2116)]


def test_patch_takes_cyrillic_from_the_donor_and_touches_nothing_else(vendor, donor, russian):
    changed = {i for i in range(7791) if record(vendor, i) != record(russian, i)}
    assert changed <= ({i for i, _ in fnt_patch.CYRILLIC} | set(fnt_patch.CROP_RECORDS)
                       | {i for i, _, _ in fnt_patch.REDRAWN})
    assert russian[:fnt_patch.DATA] == vendor[:fnt_patch.DATA] and len(russian) == len(vendor)
    for index, code in fnt_patch.CYRILLIC:
        assert record(russian, index) == donor[code * REC:(code + 1) * REC]
        assert unpack(record(russian, index))[0] < 14


@pytest.mark.parametrize('code', [0x2014, 0x2026, 0x2116])
def test_dash_ellipsis_and_numero_become_ten_pixels_wide(vendor, russian, code):
    """Cropping cannot do it: in the vendor font these pictures fill the 14 px cell, so they are drawn again."""
    before, after = (fnt_add_ukr.parse(font)[code] for font in (vendor, russian))
    assert unpack(before)[0] == unpack(crop(before))[0] == 14
    width, rows = unpack(after)
    assert width == 10 and any(rows)
    assert not any(row & 1 for row in rows), 'the last column stays blank, or the next letter would touch the picture'


def test_patch_refuses_a_font_with_another_character_in_a_redrawn_record(vendor, donor):
    records = fnt_add_ukr.parse(vendor)
    records[0x2117] = records.pop(0x2116)
    other = fnt_add_ukr.build(vendor[:16], records, bytes(417))
    with pytest.raises(ValueError, match='U\\+2116'):
        fnt_patch.patch(other, donor)


def test_patch_refuses_other_fonts_and_an_empty_donor(vendor, donor):
    with pytest.raises(ValueError):
        fnt_patch.patch(vendor[:-1], donor)
    with pytest.raises(ValueError, match='no glyph'):
        fnt_patch.patch(vendor, bytes(len(donor)))


def test_ukrainian_letters_replace_small_roman_numerals(russian, donor, ukrainian):
    before, after = fnt_add_ukr.parse(russian), fnt_add_ukr.parse(ukrainian)
    assert len(ukrainian) == len(russian) and len(after) == len(before)
    assert set(after) - set(before) == set(fnt_add_ukr.UKR)
    assert set(before) - set(after) == set(range(0x2172, 0x217A))
    assert all(after[c] == donor[c * REC:(c + 1) * REC] for c in fnt_add_ukr.UKR)
    assert all(after[c] == before[c] for c in set(before) & set(after))
    changed_index = sum(russian[o:o + 10] != ukrainian[o:o + 10] for o in range(16, fnt_add_ukr.DATA, 10))
    assert changed_index == 118


def test_ukrainian_letters_are_added_only_once(ukrainian, donor):
    with pytest.raises(ValueError):
        fnt_add_ukr.add_ukrainian(ukrainian, donor)


@pytest.mark.parametrize('stage, sectors', [('russian', [0xEE000, 0x11000]),
                                            ('ukrainian', [0xE9000, 0xEA000, 0xEE000, 0x11000])])
def test_replacing_the_font_changes_the_documented_sectors(stage, sectors, flash, request):
    font = request.getfixturevalue(stage)
    new = lfi_replace.replace_file(flash, rehearse.LFI, 'NEW_M.FNT', font)
    assert lfi_tool.validate(flash, rehearse.LFI, verbose=False)
    assert lfi_tool.validate(new, rehearse.LFI, verbose=False)
    assert new[FONT_AT:FONT_AT + len(font)] == font
    changed = lfi_replace.changed_sectors(flash, new)
    assert lfi_replace.write_order(changed, rehearse.LFI) == sectors


def test_replace_refuses_wrong_name_size_and_offset(flash, vendor):
    for lfi, name, data in ((rehearse.LFI, 'NOPE.FNT', vendor), (rehearse.LFI, 'NEW_M.FNT', vendor[:-1]),
                            (0, 'NEW_M.FNT', vendor)):
        with pytest.raises(ValueError):
            lfi_replace.replace_file(flash, lfi, name, data)


def test_validate_notices_one_wrong_byte(flash):
    for offset in (rehearse.LFI + 5, rehearse.LFI + 0x210, FONT_AT + 1000):
        broken = bytearray(flash)
        broken[offset] ^= 1
        assert not lfi_tool.validate(broken, rehearse.LFI, verbose=False)


def test_find_and_extract(flash, vendor, tmp_path):
    assert rehearse.LFI in lfi_tool.find_lfi(flash)
    lfi_tool.extract(flash, rehearse.LFI, tmp_path)
    assert len(list(tmp_path.iterdir())) == 81
    assert (tmp_path / 'NEW_M.FNT').read_bytes() == vendor
