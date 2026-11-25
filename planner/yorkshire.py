"""Current Openreach exchanges in Yorkshire telephone areas.

Names, dialling-area codes, and Openreach exchange codes. Compiled from
public exchange-area lists in November 2026. This is a reference list to
pick from. Nothing is treated as already on an OBAS card.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).resolve().parent / 'data' / 'yorkshire_exchanges.json'


@lru_cache(maxsize=1)
def yorkshire_exchanges() -> tuple[dict, ...]:
    rows = json.loads(_DATA.read_text(encoding='utf-8'))
    return tuple(rows)


def yorkshire_areas() -> list[str]:
    return sorted({row['area'] for row in yorkshire_exchanges()})


def filter_yorkshire_exchanges(area: str = '', find: str = '') -> list[dict]:
    """Return exchanges for a chosen area and/or a name or code search."""
    chosen = (area or '').strip()
    needle = (find or '').strip().casefold()
    if not chosen and not needle:
        return []
    rows = list(yorkshire_exchanges())
    if chosen and chosen != 'all':
        rows = [row for row in rows if row['area'] == chosen]
    if needle:
        rows = [
            row
            for row in rows
            if needle in row['name'].casefold()
            or needle in (row.get('code') or '').casefold()
            or needle in (row.get('std') or '')
        ]
    return rows
