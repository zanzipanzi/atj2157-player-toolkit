"""A few SVG shapes as strings. Coordinates are pixels, y grows down. Standard library only, so the result is the same
byte for byte on every computer."""
from xml.sax.saxutils import escape, quoteattr

FONT = "system-ui, -apple-system, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
ROUND = 4                                               # corner radius of the data end of a bar


def number(value):
    return ('%.2f' % value).rstrip('0').rstrip('.') if isinstance(value, float) else str(value)


def tag(name, content=None, **attributes):
    """tag('rect', x=1, stroke_width=2) -> <rect x="1" stroke-width="2"/>"""
    pairs = ''.join(' %s=%s' % (key.replace('_', '-'), quoteattr(number(value))) for key, value in attributes.items())
    return '<%s%s/>' % (name, pairs) if content is None else '<%s%s>%s</%s>' % (name, pairs, content, name)


def text(x, y, content, fill, size=13, anchor='start', weight='normal'):
    return tag('text', escape(content), x=x, y=y, fill=fill, font_size=size, text_anchor=anchor, font_weight=weight)


def rect(x, y, width, height, fill, **more):
    return tag('rect', x=x, y=y, width=width, height=height, fill=fill, **more)


def line(x1, y1, x2, y2, stroke):
    return tag('line', x1=x1, y1=y1, x2=x2, y2=y2, stroke=stroke, stroke_width=1)


def polyline(points, stroke):
    return tag('polyline', points=' '.join('%s,%s' % (number(x), number(y)) for x, y in points), fill='none',
               stroke=stroke, stroke_width=2, stroke_linejoin='round', stroke_linecap='round')


def bar(x, y, length, thickness, fill):
    """A horizontal bar: square at the baseline x, round at the data end."""
    r = min(ROUND, length / 2)
    path = 'M%s %s h%s q%s 0 %s %s v%s q0 %s %s %s h%s z' % tuple(
        number(float(v)) for v in (x, y, length - r, r, r, r, thickness - 2 * r, r, -r, r, r - length))
    return tag('path', d=path, fill=fill)


def column(x, base, width, height, fill):
    """A vertical bar that grows up from the baseline."""
    r = min(ROUND, height / 2)
    path = 'M%s %s v%s q0 %s %s %s h%s q%s 0 %s %s v%s z' % tuple(
        number(float(v)) for v in (x, base, r - height, -r, r, -r, width - 2 * r, r, r, r, height - r))
    return tag('path', d=path, fill=fill)


def hatch(name, stroke):
    """A pattern of 45 degree lines; use it as fill='url(#name)'."""
    stripe = tag('line', x1=0, y1=0, x2=0, y2=8, stroke=stroke, stroke_width=2)
    return tag('defs', tag('pattern', stripe, id=name, width=8, height=8, patternUnits='userSpaceOnUse',
                           patternTransform='rotate(45)'))


def document(width, height, title, shapes):
    body = '\n'.join([tag('title', escape(title)), *shapes])
    return tag('svg', '\n%s\n' % body, xmlns='http://www.w3.org/2000/svg', width=width, height=height,
               viewBox='0 0 %d %d' % (width, height), font_family=FONT, role='img') + '\n'
