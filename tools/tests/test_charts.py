"""docs/charts: the pictures in docs/img are what the script draws from docs/charts/data, and nothing else."""
import csv
import random
import re
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'docs' / 'charts'))

import fnt_patch  # noqa: E402
import lfi_replace  # noqa: E402
import make_charts  # noqa: E402
import measure  # noqa: E402
import rehearse  # noqa: E402

IMG = ROOT / 'docs' / 'img'
NOTES = [ROOT / 'docs' / ('technical-notes%s.md' % suffix) for suffix in ('', '.uk', '.ru')]


@pytest.mark.parametrize('name', sorted(make_charts.CHARTS))
@pytest.mark.parametrize('theme', sorted(make_charts.THEMES))
def test_picture_is_up_to_date(name, theme):
    """If this fails, run `python docs/charts/make_charts.py`."""
    assert (IMG / ('chart_%s.%s.svg' % (name, theme))).read_text(encoding='utf-8') == make_charts.draw(name, theme)


def test_no_picture_without_a_script():
    expected = {'chart_%s.%s.svg' % (name, theme) for name in make_charts.CHARTS for theme in make_charts.THEMES}
    assert {p.name for p in IMG.iterdir()} == expected | {'social-preview.png', 'player-four-states.jpg'}


@pytest.mark.parametrize('page', NOTES, ids=lambda p: p.name)
def test_every_picture_is_shown_in_both_themes(page):
    text = page.read_text(encoding='utf-8')
    for name in make_charts.CHARTS:
        assert 'srcset="img/chart_%s.dark.svg"' % name in text and 'src="img/chart_%s.light.svg"' % name in text


@pytest.mark.parametrize('name', sorted(make_charts.CHARTS))
def test_text_stays_inside_the_picture(name):
    """A rough bound, 0.62 em for a character: nothing may be cut off with a wider system font."""
    svg = ElementTree.fromstring(make_charts.draw(name, 'light'))
    width, height = (float(svg.get(side)) for side in ('width', 'height'))
    for text in svg.iter('{http://www.w3.org/2000/svg}text'):
        x, y, size = (float(text.get(key)) for key in ('x', 'y', 'font-size'))
        length = 0.62 * size * len(text.text)
        left = x - length * {'start': 0, 'middle': 0.5, 'end': 1}[text.get('text-anchor')]
        assert left >= 0 and left + length <= width and size <= y <= height, text.text


@pytest.mark.parametrize('name', sorted(make_charts.CHARTS))
def test_pictures_follow_the_punctuation_rules(name):
    """The same rules as for the documents, see test_docs.py. The pictures are shared by three languages."""
    assert not re.search(r'[\u2013\u2014\u00b7\u2022\u2600-\u27bf]', make_charts.draw(name, 'dark'))


def test_ram_map_agrees_with_the_notes():
    text = NOTES[0].read_text(encoding='utf-8')
    for start, _, _ in make_charts.RAM_REGIONS:
        assert '0x%X' % start in text


def rows(path):
    with open(path, encoding='utf-8', newline='') as file:
        return list(csv.reader(file))[1:]


def test_glyph_widths_are_the_ones_in_the_notes():
    widths = [(int(before), int(after)) for _, before, after in rows(make_charts.DATA / 'glyph_widths.csv')]
    after = [w for _, w in widths]
    assert len(widths) == 66 and {b for b, _ in widths} == {14}
    assert (min(after), max(after), '%.2f' % (sum(after) / 66)) == (5, 12, '7.92')


@pytest.fixture(scope='module')
def dumps():
    """(raw, plain, plain with the narrow font) of the synthetic player from the rehearsal."""
    font = rehearse.make_font()
    plain = rehearse.make_flash(font)
    after = lfi_replace.replace_file(plain, rehearse.LFI, 'NEW_M.FNT', fnt_patch.patch(font, rehearse.make_donor()))
    return rehearse.scramble(plain), plain, after


def test_measure_entropy_of_a_dump(dumps):
    measured = measure.entropy_rows(*dumps[:2])
    assert len(measured) == 256 and measured[1][0] == '0x4000'
    assert measured[250] == ('0x3E8000', '0.00', '0.00'), 'an erased block'


def test_measure_file_sizes(dumps):
    sizes = measure.lfi_rows(dumps[1])
    assert len(sizes) == 16 and sizes == sorted(sizes, key=lambda row: -row[1])
    assert ('NEW_M.FNT', rehearse.FONT_SIZE_BYTES) in sizes


def test_measure_glyph_widths(dumps):
    widths = measure.width_rows(dumps[1], dumps[2])
    assert len(widths) == 66 and widths[0][:2] == ('U+0401', 14)
    assert all(5 <= after <= 12 for _, _, after in widths)


def test_measure_scrambler_models(dumps):
    first = 0x11400                                    # the boot area of the synthetic image is noise, start at the LFI
    models = measure.model_rows(*(dump[first:first + 64 * 512] for dump in dumps[:2]))
    assert [row[0] for row in models] == [row[0] for row in rows(make_charts.DATA / 'scrambler_models.csv')]
    assert models[0][2:] == (512, 64 * 512), 'the byte index has 512 values'


def test_entropy():
    assert measure.entropy(bytes(4096)) == 0
    assert measure.entropy(bytes(range(256)) * 16) == 8
    assert 7.9 < measure.entropy(random.Random(1).randbytes(4096)) < 8


def test_conflicts_counts_samples_that_differ_from_the_first_one():
    samples = [(b'a', 1), (b'a', 1), (b'a', 2), (b'b', 7), (b'a', 1)]
    assert measure.conflicts(samples) == (1, 2, 5)


def test_histogram_refuses_a_width_without_a_column(monkeypatch):
    monkeypatch.setattr(make_charts, 'read_csv', lambda name: [['U+0416', '14', '15']])
    with pytest.raises(ValueError, match='5..14'):
        make_charts.width_hist(make_charts.THEMES['light'])
