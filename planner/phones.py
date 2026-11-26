"""Parse phone numbers for the personal numbers list."""

from __future__ import annotations

import re


def normalise_phone_label(value: str) -> str:
    return ' '.join((value or '').split())


def canonical_tel(raw: str) -> str | None:
    """
    Dial string for a UK number or a short code.

    ``07700 900123`` and ``+44 7700 900123`` both become ``+447700900123``.
    Short codes such as ``150`` stay as digits.
    """
    text = (raw or '').strip()
    if not text or re.search(r'[A-Za-z]', text):
        return None
    international = text.startswith('+') or text.startswith('00')
    digits = re.sub(r'\D', '', text)
    if text.startswith('00'):
        digits = digits[2:]
    if not digits or len(digits) < 3 or len(digits) > 15:
        return None
    if digits.startswith('44') and (international or len(digits) >= 11):
        if international or len(digits) >= 11:
            return '+' + digits
    if digits.startswith('0') and 10 <= len(digits) <= 13:
        return '+44' + digits[1:]
    if len(digits) == 10 and digits.startswith('7'):
        return '+44' + digits
    if len(digits) <= 6:
        return digits
    if international:
        return '+' + digits
    return None


def format_phone_display(tel: str) -> str:
    """Readable UK grouping. Other numbers are returned as stored."""
    if not tel.startswith('+44'):
        return tel
    national = '0' + tel[3:]
    if len(national) == 11 and national.startswith('07'):
        return f'{national[:5]} {national[5:8]} {national[8:]}'
    if len(national) == 11 and national.startswith('02'):
        return f'{national[:3]} {national[3:7]} {national[7:]}'
    if len(national) == 11 and national.startswith(('01', '03', '08')):
        if national.startswith('01'):
            return f'{national[:5]} {national[5:]}'
        return f'{national[:4]} {national[4:7]} {national[7:]}'
    if len(national) == 10 and national.startswith('0800'):
        return f'{national[:4]} {national[4:7]} {national[7:]}'
    return national


def parse_phone_lines(raw: str) -> tuple[list[dict], list[str]]:
    """
    One number per line: ``Label | number`` or ``Label | number | note``.

    Blank lines and lines starting with # are ignored. The same number
    twice in one paste is kept once.
    """
    rows: list[dict] = []
    errors: list[str] = []
    seen: set[str] = set()
    for lineno, line in enumerate((raw or '').splitlines(), start=1):
        text = (line or '').strip()
        if not text or text.startswith('#'):
            continue
        if '|' in text:
            parts = text.split('|')
        elif '\t' in text:
            parts = text.split('\t')
        else:
            errors.append(f'Line {lineno} needs a label and a number, separated by |.')
            continue
        parts = [normalise_phone_label(part) for part in parts]
        parts = [part for part in parts if part]
        if len(parts) < 2:
            errors.append(f'Line {lineno} needs a label and a number.')
            continue
        label, number = parts[0], parts[1]
        notes = ' '.join(parts[2:]) if len(parts) > 2 else ''
        if len(label) > 120:
            errors.append(f'“{label[:40]}…” is too long.')
            continue
        tel = canonical_tel(number)
        if not tel:
            errors.append(f'“{number}” is not a phone number.')
            continue
        if tel in seen:
            continue
        seen.add(tel)
        rows.append({
            'label': label,
            'number': format_phone_display(tel),
            'tel': tel,
            'notes': notes[:255],
        })
    return rows, errors
