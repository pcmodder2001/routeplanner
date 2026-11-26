"""Shared contact numbers for the phones page.

One card per phone number. Where a number has several uses, the card keeps
the main name and lists the other uses underneath. 0800 678 1111 is DCOE.
"""

from __future__ import annotations

from functools import lru_cache

from .phones import canonical_tel, format_phone_display


def _n(raw: str, label: str = '') -> dict:
    return {'raw': raw, 'label': label}


_DIRECTORY = (
    {
        'group': 'CP numbers',
        'name': 'BT Retail',
        'numbers': (_n('08000223090'), _n('0800800150')),
        'uses': ('BT Consumer, new hub required',),
    },
    {
        'group': 'CP numbers',
        'name': 'BT Retail FTTP',
        'numbers': (_n('08005874787'),),
    },
    {
        'group': 'CP numbers',
        'name': 'BT Wholesale',
        'numbers': (_n('08006781107'),),
    },
    {
        'group': 'CP numbers',
        'name': 'BT Business',
        'numbers': (_n('0800800152'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Daisy Communications',
        'numbers': (_n('03333200999'),),
    },
    {
        'group': 'CP numbers',
        'name': 'EE',
        'numbers': (_n('08000798586'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Fujitsu (AKA Post Office)',
        'numbers': (_n('08452238333'),),
        'uses': ('Post Office',),
    },
    {
        'group': 'CP numbers',
        'name': 'Gamma Telecom',
        'numbers': (_n('08081788000'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Incom Telecom',
        'numbers': (_n('01617884400'),),
    },
    {
        'group': 'CP numbers',
        'name': 'KNNS 24/7',
        'numbers': (_n('01355200539'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Morrison Utilities 24/7',
        'numbers': (_n('01322917890'),),
    },
    {
        'group': 'CP numbers',
        'name': 'NowTV',
        'numbers': (_n('03303323050'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Ocean Telecom',
        'numbers': (_n('01284729869'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Origin Broadband',
        'numbers': (_n('03300241777'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Plusnet',
        'numbers': (_n('08456100350'),),
    },
    {
        'group': 'CP numbers',
        'name': 'SKY',
        'numbers': (_n('03332022159'),),
    },
    {
        'group': 'CP numbers',
        'name': 'SKY Business',
        'numbers': (_n('08442411611'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk Consumer Repair',
        'numbers': (_n('03451720098'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk FTTP Engineer Direct',
        'numbers': (_n('03451729977'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk Provision Support',
        'numbers': (_n('01348218272'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk FTTP Support',
        'numbers': (_n('03451720074'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk Wholesale and Business',
        'numbers': (_n('03451720102'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TalkTalk G.FAST Support',
        'numbers': (_n('08002315615'),),
    },
    {
        'group': 'CP numbers',
        'name': 'TAMS / TIES',
        'numbers': (_n('08000329941'),),
        'uses': ('Option 1: TIES pairs', 'Option 2: TAM ports'),
    },
    {
        'group': 'CP numbers',
        'name': 'Telent 24/7',
        'numbers': (_n('0800526015'),),
    },
    {
        'group': 'CP numbers',
        'name': 'THUS Ltd',
        'numbers': (_n('03333040895'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Updata Infrastructure',
        'numbers': (_n('01737235710'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Utility Warehouse',
        'numbers': (_n('03337770555'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Virgin Business',
        'numbers': (_n('08000520800'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Virgin (Damages / open cabs)',
        'numbers': (_n('03330005925'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Vodafone',
        'numbers': (_n('01635692117'),),
    },
    {
        'group': 'CP numbers',
        'name': 'Western Power damage',
        'numbers': (_n('08006783105'),),
        'uses': ('If a JUP has fallen',),
    },
    {
        'group': 'CP numbers',
        'name': 'ZEN',
        'numbers': (_n('01706900239'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'A1024 Safety Helpdesk',
        'numbers': (_n('08001695098'),),
        'uses': ('Network Repair Team',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Accident Incident Reporting',
        'numbers': (_n('0800671345'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'BT Facilities Services',
        'numbers': (_n('0800223388'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'BT Mobile',
        'numbers': (_n('08456099911'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'BT Security',
        'numbers': (_n('0800321999'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'DCOE',
        'numbers': (_n('08006781111'),),
        'uses': (
            'Coach on Demand: option 4',
            'Commons Control: option 3, then 7, then your region',
            'Engineering Services: option 1 then 5 (excludes 21CN provision)',
            'Fluidity provision: option 1, 6, 2',
            'Fluidity repair: option 2, 6, 2',
            'G.FAST helpdesk: option 1.4 provision, option 2.4 repair',
            'RTWF: option 3',
            'SOGEA helpdesk: option 1.3 provision, option 2.3 repair',
        ),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Eclipse',
        'numbers': (_n('08000665378'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Exchange Services',
        'numbers': (_n('0800671133'),),
        'uses': ('Frames Control',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Field People',
        'numbers': (_n('0800672140'),),
        'uses': ('Reporting absence or sick',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'FTTC SI Helpdesk',
        'numbers': (_n('08000328216'),),
        'uses': ('Frames status / voice checker',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'FTTP Control (South)',
        'numbers': (_n('08001693990'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'FTTP Co-ord',
        'numbers': (_n('08000121191'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'FTTP Tiger',
        'numbers': (_n('01173046209'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'High Voltage on MDF',
        'numbers': (_n('08009172363'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Holman Fleet Solutions App Support',
        'numbers': (_n('08444720247'),),
        'emails': ('CIS@holman.co.uk',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Holman General Help',
        'numbers': (_n('08009179222'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'HR',
        'numbers': (_n('08001814321'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'ISDN Line Test System IFETS',
        'numbers': (_n('0800833319'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'KNNS OOH',
        'numbers': (_n('02036689659'),),
        'uses': ('External civil supplier. Code 4549',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Laptop and iPhone Support Helpdesk',
        'numbers': (_n('08001694747'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'LLU Test',
        'numbers': (_n('08000282738'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'LPA Field Survey Helpdesk',
        'numbers': (_n('08009176823'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Morrison Utility Service OOH',
        'numbers': (_n('08081080104'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'NGA Operations',
        'numbers': (_n('08006816672'),),
        'uses': ('Multiple DSLAM port failures, or an open LUMS case',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Number Port',
        'numbers': (_n('08007318163'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'OOH Control',
        'numbers': (_n('0800374541'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Paygroup',
        'numbers': (_n('0800515465'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Payphone Department',
        'numbers': (_n('0800345144'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Payphones',
        'numbers': (_n('0800661610'),),
        'uses': ('In case of RTC',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Pole Test Control',
        'numbers': (_n('08000858262'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Pole Top Rescue',
        'numbers': (_n('03306780488'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Private Wire Control',
        'numbers': (_n('08005870311'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Public Liability Claims',
        'numbers': (_n('01133829887'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Redcare',
        'numbers': (
            _n('03316661434'),
            _n('0800672267', 'To close off'),
            _n('0800800628'),
        ),
    },
    {
        'group': 'Openreach numbers',
        'name': 'Redcare L2C',
        'numbers': (_n('0800673222'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'SGMU',
        'numbers': (_n('08001698541'),),
        'uses': ('21CN and UXD5',),
    },
    {
        'group': 'Openreach numbers',
        'name': 'SMC',
        'numbers': (_n('08003457101'),),
    },
    {
        'group': 'Openreach numbers',
        'name': 'South Wales Triage SD',
        'numbers': (_n('03316698330'),),
    },
    {
        'group': 'Helpful numbers',
        'name': 'Employee Assistance Programme',
        'numbers': (_n('08009176767'),),
        'uses': (
            '24/7 counselling, support, information and advice. Legal, practical, financial support and debt advice.',
        ),
    },
    {
        'group': 'Helpful numbers',
        'name': 'Peer2Peer',
        'emails': ('listen@bt.com',),
        'uses': ('Mental health confidential support',),
    },
    {
        'group': 'Helpful numbers',
        'name': 'Vita Health Group',
        'numbers': (_n('03332220712'),),
        'uses': ('Physio. Formerly Rehab Works.',),
    },
)


def _prepare(item: dict) -> dict:
    numbers = []
    for number in item.get('numbers') or ():
        tel = canonical_tel(number['raw'])
        if not tel:
            raise ValueError(f'{item["name"]} has an unusable number {number["raw"]}')
        numbers.append({
            'tel': tel,
            'display': format_phone_display(tel),
            'label': number.get('label') or '',
        })
    emails = tuple(item.get('emails') or ())
    uses = tuple(item.get('uses') or ())
    copy_bits = [item['name']]
    if numbers:
        copy_bits.append(' or '.join(number['display'] for number in numbers))
    if emails:
        copy_bits.append(' '.join(emails))
    if uses:
        copy_bits.append('; '.join(uses))
    blob = ' '.join(
        [item['name'], item['group'], *emails, *uses]
        + [number['display'] for number in numbers]
        + [number['tel'] for number in numbers]
        + [number['label'] for number in numbers]
    ).casefold()
    return {
        'group': item['group'],
        'name': item['name'],
        'numbers': numbers,
        'emails': emails,
        'uses': uses,
        'copy': ' — '.join(copy_bits),
        '_blob': blob,
    }


@lru_cache(maxsize=1)
def contact_rows() -> tuple[dict, ...]:
    rows = tuple(_prepare(item) for item in _DIRECTORY)
    owner: dict[str, str] = {}
    for row in rows:
        for number in row['numbers']:
            previous = owner.get(number['tel'])
            if previous and previous != row['name']:
                raise ValueError(f'{number["display"]} is on both {previous} and {row["name"]}')
            owner[number['tel']] = row['name']
    return rows


GROUP_ORDER = (
    ('cp', 'CP numbers'),
    ('openreach', 'Openreach numbers'),
    ('helpful', 'Helpful numbers'),
)
GROUP_TITLE = {key: title for key, title in GROUP_ORDER}
GROUP_KEY = {title: key for key, title in GROUP_ORDER}


def seed_contact_dicts() -> list[dict]:
    """Initial admin records. One card per name, extras on later numbers."""
    rows = []
    for index, item in enumerate(_DIRECTORY):
        numbers = list(item.get('numbers') or ())
        extras = []
        for number in numbers[1:]:
            label = (number.get('label') or '').strip()
            raw = number['raw']
            extras.append(f'{label} | {raw}' if label else raw)
        emails = item.get('emails') or ()
        rows.append({
            'group': GROUP_KEY[item['group']],
            'name': item['name'],
            'number': numbers[0]['raw'] if numbers else '',
            'extra_numbers': '\n'.join(extras),
            'email': emails[0] if emails else '',
            'notes': '\n'.join(item.get('uses') or ()),
            'sort_order': (index + 1) * 10,
        })
    return rows


def numbers_from_fields(number: str, extra_numbers: str) -> list[dict]:
    specs: list[tuple[str, str]] = []
    if (number or '').strip():
        specs.append(('', number.strip()))
    for line in (extra_numbers or '').splitlines():
        text = line.strip()
        if not text:
            continue
        if '|' in text:
            label, raw = text.split('|', 1)
            specs.append((label.strip(), raw.strip()))
        else:
            specs.append(('', text))
    built = []
    for label, raw in specs:
        tel = canonical_tel(raw)
        built.append({
            'tel': tel or '',
            'display': format_phone_display(tel) if tel else raw,
            'label': label,
        })
    return built


def present_contact(contact) -> dict:
    numbers = numbers_from_fields(contact.number, contact.extra_numbers)
    email = (contact.email or '').strip()
    emails = (email,) if email else ()
    uses = tuple(
        line.strip() for line in (contact.notes or '').splitlines() if line.strip()
    )
    group = contact.group
    if isinstance(group, str):
        group_key = group
        title = GROUP_TITLE.get(group, group)
    else:
        group_key = group.pk
        title = group.name
    copy_bits = [contact.name]
    if numbers:
        copy_bits.append(' or '.join(number['display'] for number in numbers))
    if emails:
        copy_bits.append(' '.join(emails))
    if uses:
        copy_bits.append('; '.join(uses))
    blob = ' '.join(
        [contact.name, title, *emails, *uses]
        + [number['display'] for number in numbers]
        + [number['tel'] for number in numbers]
        + [number['label'] for number in numbers]
    ).casefold()
    return {
        'group': group_key,
        'title': title,
        'name': contact.name,
        'numbers': numbers,
        'emails': emails,
        'uses': uses,
        'copy': ' — '.join(copy_bits),
        '_blob': blob,
    }


def contact_groups(contacts, find: str = '') -> list[dict]:
    """Cards grouped for the phones page. Search matches name, number, or use.

    Pass contacts already ordered by group, then name. A new group shows up
    wherever that order places it.
    """
    query = (find or '').casefold().strip()
    groups: list[dict] = []
    current = None
    for contact in contacts:
        row = present_contact(contact)
        if query and query not in row['_blob']:
            continue
        if current is None or current['key'] != row['group']:
            current = {'key': row['group'], 'title': row['title'], 'rows': []}
            groups.append(current)
        current['rows'].append(row)
    return groups
