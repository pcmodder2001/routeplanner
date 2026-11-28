from django.db import migrations


FAULT_NAMES = ('HR', 'Bridge Tap', 'Modem not in sync', 'PCP Tie pair issue')
FAULT_SLUGS = ('sogea-hr', 'sogea-bridge-tap', 'sogea-modem-sync', 'sogea-pcp-tie')


def add_sogea_fault_pages(apps, schema_editor):
    from planner.line_help import LINE_TEST_DETAILS, SOGEA_FAULT_LIST

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    for row in LINE_TEST_DETAILS:
        if LineTestCard.objects.filter(slug=row['slug']).exists():
            continue
        card = LineTestCard.objects.create(
            slug=row['slug'],
            group='job_type',
            swatch='test-job',
            button_label=row['button'],
            title=row['title'],
            summary=row['summary'],
            sort_order=row['sort_order'],
        )
        for index, (label, body) in enumerate(row['facts']):
            LineTestFact.objects.create(
                card=card,
                label=label,
                body=body,
                sort_order=(index + 1) * 10,
            )

    for fact in LineTestFact.objects.filter(card__slug='sogea-repair'):
        body = (fact.body or '').replace('\r\n', '\n')
        if (
            all(name in body for name in FAULT_NAMES)
            and 'please click on the relevant fault' in body.lower()
        ):
            fact.body = SOGEA_FAULT_LIST
            fact.save(update_fields=['body'])


def remove_sogea_fault_pages(apps, schema_editor):
    from planner.line_help import SOGEA_FAULT_LIST

    LineTestFact = apps.get_model('planner', 'LineTestFact')
    previous = (
        'HR\n\nBridge Tap\n\nModem not in sync\n\nPCP Tie pair issue\n\n'
        'please click on the relevant fault to show more details.'
    )
    for fact in LineTestFact.objects.filter(card__slug='sogea-repair', body=SOGEA_FAULT_LIST):
        fact.body = previous
        fact.save(update_fields=['body'])
    apps.get_model('planner', 'LineTestCard').objects.filter(slug__in=FAULT_SLUGS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0025_install_types'),
    ]

    operations = [
        migrations.RunPython(add_sogea_fault_pages, remove_sogea_fault_pages),
    ]
