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


def add_field_guide_links(apps, schema_editor):
    from planner.line_help import FIELD_GUIDE_LINKS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    for slug, guide_list in FIELD_GUIDE_LINKS.items():
        card = LineTestCard.objects.filter(slug=slug).first()
        if card is None:
            continue

        facts = list(card.facts.order_by('sort_order', 'id'))
        updated = False
        for fact in facts:
            if not _has_guide_links(fact.body, guide_list):
                continue
            if _normalise(fact.body) != _normalise(guide_list) or fact.label != 'Field guides':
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


def remove_field_guide_links(apps, schema_editor):
    from planner.line_help import FIELD_GUIDE_LINKS

    LineTestFact = apps.get_model('planner', 'LineTestFact')
    for slug, guide_list in FIELD_GUIDE_LINKS.items():
        for fact in LineTestFact.objects.filter(card__slug=slug, label='Field guides'):
            if _normalise(fact.body) == _normalise(guide_list):
                # Keep copper's original guide fact from 0029 only if it still matches.
                if slug == 'copper-repair':
                    continue
                fact.delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0029_copper_field_guides'),
    ]

    operations = [
        migrations.RunPython(add_field_guide_links, remove_field_guide_links),
    ]
