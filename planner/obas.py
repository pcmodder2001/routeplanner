"""Parse exchange names for the OBAS card list."""

from __future__ import annotations


def normalise_exchange_name(name: str) -> str:
    return ' '.join((name or '').split())


def parse_exchange_lines(raw: str) -> tuple[list[dict], list[str]]:
    """
    One exchange per line.

    A line is a name, or ``Name | note``. Blank lines and lines starting
    with # are ignored. Repeated names in the same paste are kept once.
    """
    rows: list[dict] = []
    errors: list[str] = []
    seen: set[str] = set()
    for line in (raw or '').splitlines():
        text = (line or '').strip()
        if not text or text.startswith('#'):
            continue
        name, notes = text, ''
        if '|' in text:
            name, notes = text.split('|', 1)
        elif '\t' in text:
            name, notes = text.split('\t', 1)
        name = normalise_exchange_name(name)
        notes = normalise_exchange_name(notes)
        if not name:
            continue
        if len(name) > 120:
            errors.append(f'“{name[:40]}…” is too long.')
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        rows.append({'name': name, 'notes': notes[:255]})
    return rows, errors
