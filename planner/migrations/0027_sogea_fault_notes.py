from django.db import migrations

PLACEHOLDER = 'Add the detail for this fault here.'


def add_sogea_fault_notes(apps, schema_editor):
    from planner.line_help import LINE_TEST_DETAILS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    for row in LINE_TEST_DETAILS:
        card = LineTestCard.objects.filter(slug=row['slug']).first()
        if card is None:
            continue
        bodies = list(card.facts.order_by('sort_order', 'id').values_list('body', flat=True))
        if bodies and bodies != [PLACEHOLDER]:
            continue
        card.summary = row['summary']
        card.save(update_fields=['summary'])
        card.facts.all().delete()
        for index, (label, body) in enumerate(row['facts']):
            LineTestFact.objects.create(
                card=card,
                label=label,
                body=body,
                sort_order=(index + 1) * 10,
            )


def restore_placeholder(apps, schema_editor):
    from planner.line_help import LINE_TEST_DETAILS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    for row in LINE_TEST_DETAILS:
        card = LineTestCard.objects.filter(slug=row['slug']).first()
        if card is None:
            continue
        card.summary = ''
        card.save(update_fields=['summary'])
        card.facts.all().delete()
        LineTestFact.objects.create(
            card=card,
            label='Detail',
            body=PLACEHOLDER,
            sort_order=10,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0026_sogea_fault_pages'),
    ]

    operations = [
        migrations.RunPython(add_sogea_fault_notes, restore_placeholder),
    ]
