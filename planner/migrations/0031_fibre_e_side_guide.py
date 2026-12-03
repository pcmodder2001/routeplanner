from django.db import migrations


def _normalise(body: str) -> str:
    return (body or '').replace('\r\n', '\n').strip()


def _has_guide_links(body: str, expected: str) -> bool:
    text = _normalise(body)
    wanted = [
        line[2:].strip()
        for line in expected.split('\n')
        if line.startswith('- ')
    ]
    return bool(wanted) and all(name in text for name in wanted)


def add_fibre_e_side_guide(apps, schema_editor):
    from planner.line_help import FIELD_GUIDE_LINKS, LINE_TEST_DETAILS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    fibre = next(
        (row for row in LINE_TEST_DETAILS if row['slug'] == 'fibre-new-e-side'),
        None,
    )
    if fibre is not None and not LineTestCard.objects.filter(slug=fibre['slug']).exists():
        card = LineTestCard.objects.create(
            slug=fibre['slug'],
            group='job_type',
            swatch='test-job',
            button_label=fibre['button'],
            title=fibre['title'],
            summary=fibre['summary'],
            sort_order=fibre['sort_order'],
        )
        for index, (label, body) in enumerate(fibre['facts']):
            LineTestFact.objects.create(
                card=card,
                label=label,
                body=body,
                sort_order=(index + 1) * 10,
            )

    # Refresh copper E-side copy now that SOGEA is excluded.
    copper_e = next(
        (row for row in LINE_TEST_DETAILS if row['slug'] == 'copper-new-e-side'),
        None,
    )
    if copper_e is not None:
        card = LineTestCard.objects.filter(slug=copper_e['slug']).first()
        if card is not None:
            card.summary = copper_e['summary']
            card.button_label = copper_e['button']
            card.title = copper_e['title']
            card.save(update_fields=['summary', 'button_label', 'title'])
            card.facts.all().delete()
            for index, (label, body) in enumerate(copper_e['facts']):
                LineTestFact.objects.create(
                    card=card,
                    label=label,
                    body=body,
                    sort_order=(index + 1) * 10,
                )

    for slug, guide_list in FIELD_GUIDE_LINKS.items():
        card = LineTestCard.objects.filter(slug=slug).first()
        if card is None:
            continue
        facts = list(card.facts.order_by('sort_order', 'id'))
        updated = False
        for fact in facts:
            label = (fact.label or '').strip().casefold()
            if label == 'field guides' or _has_guide_links(fact.body, guide_list) or (
                'Finding a new copper E side' in (fact.body or '')
                and slug in {'sogea-repair', 'managed-install', 'sogea-sim'}
            ):
                fact.label = 'Field guides'
                fact.body = guide_list
                fact.save(update_fields=['label', 'body'])
                updated = True
                break
        if updated:
            continue
        next_order = (facts[-1].sort_order + 10) if facts else 10
        LineTestFact.objects.create(
            card=card,
            label='Field guides',
            body=guide_list,
            sort_order=next_order,
        )


def remove_fibre_e_side_guide(apps, schema_editor):
    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    spare_only = (
        '- Finding a spare pair from DP\n'
        '\n'
        'please click on the relevant guide to show more details.'
    )
    for slug in ('sogea-repair', 'managed-install', 'sogea-sim', 'fttc-repair'):
        for fact in LineTestFact.objects.filter(card__slug=slug, label='Field guides'):
            fact.body = spare_only
            fact.save(update_fields=['body'])

    LineTestCard.objects.filter(slug='fibre-new-e-side').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0030_link_field_guides'),
    ]

    operations = [
        migrations.RunPython(add_fibre_e_side_guide, remove_fibre_e_side_guide),
    ]
