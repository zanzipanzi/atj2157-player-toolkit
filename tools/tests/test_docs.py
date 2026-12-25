"""The documentation: links and anchors resolve, and the three language versions stay in step."""
import re
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
PAGES = sorted([*ROOT.glob('*.md'), *(ROOT / 'docs').glob('*.md'), ROOT / 'payload' / 'README.md'])
TRANSLATED = ['README', 'CHANGELOG', 'TODO', 'docs/technical-notes', 'docs/reproduce', 'docs/where-to-get']


def without_code(text):
    return re.sub(r'^\s*```.*?^\s*```', '', text, flags=re.S | re.M)


def headings(text):
    return re.findall(r'^(#+) (.+)$', without_code(text), flags=re.M)


def anchors(path):
    """GitHub's rule: lower case, drop everything but letters, digits, spaces, - and _, then spaces to dashes."""
    titles = (re.sub(r'\[([^]]*)\]\([^)]*\)', r'\1', title) for _, title in headings(path.read_text(encoding='utf-8')))
    return {re.sub(r'[^\w\- ]', '', title.lower()).replace(' ', '-') for title in titles}


@pytest.mark.parametrize('page', PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_resolve(page):
    broken = []
    for target in re.findall(r'\]\(([^)\s]+)\)|(?:src|srcset)="([^"]+)"', page.read_text(encoding='utf-8')):
        target = target[0] or target[1]
        if re.match(r'[a-z]+:', target):
            continue
        name, _, anchor = target.partition('#')
        path = (page.parent / name).resolve() if name else page
        if not path.exists() or anchor and urllib.parse.unquote(anchor) not in anchors(path):
            broken.append(target)
    assert not broken


@pytest.mark.parametrize('name', TRANSLATED)
def test_translations_have_the_same_structure(name):
    """Same headings levels, same table rows, same code blocks count, same numbers in backticks."""
    shapes = {}
    for suffix in ('', '.uk', '.ru'):
        text = (ROOT / (name + suffix + '.md')).read_text(encoding='utf-8')
        shapes[suffix] = {
            'headings': [len(level) for level, _ in headings(text)],
            'table rows': len(re.findall(r'^\|', text, flags=re.M)),
            'code fences': len(re.findall(r'^\s*```', text, flags=re.M)),
            'bullets': len(re.findall(r'^\s*(?:-|\d+\.) ', without_code(text), flags=re.M)),
            'constants': sorted(set(re.findall(r'0x[0-9A-Fa-f]{2,}', text))),
        }
    assert shapes['.uk'] == shapes['']
    assert shapes['.ru'] == shapes['']


@pytest.mark.parametrize('page', [p for p in PAGES if p.name != 'CODE_OF_CONDUCT.md'], ids=lambda p: str(p.relative_to(ROOT)))
def test_plain_punctuation(page):
    """No dashes inside a sentence, no divider lines, no dot separators and no pictograms."""
    text = re.sub(r'`[^`\n]*`', '``', without_code(page.read_text(encoding='utf-8')))
    text = re.sub(r'\| - (?=\|)', '| ', text)  # an empty table cell
    found = re.findall(r'[\u2013\u2014\u00b7\u2022\u2600-\u27bf\U0001f300-\U0001faff]|\S -{1,2} |^-{3,}$', text, flags=re.M)
    assert not found


@pytest.mark.parametrize('page', ['CHANGELOG.md', 'CHANGELOG.uk.md', 'CHANGELOG.ru.md'])
def test_changelog_starts_with_the_package_version(page):
    version = re.search(r'^version = "(.+)"$', (ROOT / 'pyproject.toml').read_text(encoding='utf-8'), flags=re.M).group(1)
    newest = re.search(r'^## (\S+)', (ROOT / page).read_text(encoding='utf-8'), flags=re.M).group(1)
    assert newest == version


def test_check_player_reports_the_package_version():
    version = re.search(r'^TOOLKIT_VERSION=(.+)$', (ROOT / 'payload/host/lib.sh').read_text(encoding='utf-8'), flags=re.M).group(1)
    assert 'version = "%s"' % version in (ROOT / 'pyproject.toml').read_text(encoding='utf-8')


@pytest.mark.parametrize('form', sorted((ROOT / '.github').rglob('*.yml')), ids=lambda p: p.name)
def test_yaml_values_with_a_colon_are_quoted(form):
    """An unquoted ': ' inside a value breaks the file, and GitHub then ignores it without a word."""
    text = re.sub(r'(?m)^( *)(?:- )?[\w-]+: [|>]\n(?:\1 +.*\n|\n)+', '', form.read_text(encoding='utf-8'))
    assert not re.findall(r'^\s*(?:- )?[\w-]+: (?![\'"\[{#]).*?: .*$', text, flags=re.M)
