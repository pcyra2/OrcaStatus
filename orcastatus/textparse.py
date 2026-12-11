"""Small regex helpers shared by the input and output parsers."""
import re

#: Regex for any float or int literal (sign and exponent optional).
NUM = r"[-+]?\d+\.?\d*(?:[eE][-+]?\d+)?"


def _cast(match, cast):
    groups = match.groups() or (match.group(0),)
    vals = tuple(cast(g) if g is not None else None for g in groups)
    return vals[0] if len(vals) == 1 else vals


def find_all(pattern, text, cast=float, flags=re.MULTILINE):
    """Return every match of ``pattern`` with its groups cast (a scalar for one group)."""
    return [_cast(m, cast) for m in re.finditer(pattern, text, flags)]


def find_last(pattern, text, cast=float, default=None, flags=re.MULTILINE):
    """Return the last match of ``pattern`` (cast) or ``default``."""
    found = find_all(pattern, text, cast, flags)
    return found[-1] if found else default


def split_on(pattern, text, flags=re.MULTILINE):
    """Split ``text`` into blocks that each start with a match of ``pattern``.

    Text before the first match is discarded.
    """
    starts = [m.start() for m in re.finditer(pattern, text, flags)]
    return [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


def table_rows(block, row_regex, casts):
    """Return a list of tuples for every line of ``block`` matching ``row_regex``."""
    rows = []
    for m in re.finditer(row_regex, block, re.MULTILINE):
        rows.append(tuple(c(g) for c, g in zip(casts, m.groups())))
    return rows


def between(text, start, end=None):
    """Return the text after the last match of ``start`` up to ``end`` (or the end)."""
    blocks = split_on(start, text)
    if not blocks:
        return ""
    block = blocks[-1]
    if end:
        m = re.search(end, block[1:], re.MULTILINE)
        if m:
            block = block[: m.start() + 1]
    return block


def strip_input_echo(text):
    """Remove the ``|  12> ...`` input echo so comments cannot match output markers."""
    return re.sub(r"^\|\s*\d+>.*\n", "", text, flags=re.MULTILINE)
