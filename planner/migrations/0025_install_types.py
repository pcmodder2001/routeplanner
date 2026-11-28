from django.db import migrations


def add_install_types(apps, schema_editor):
    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    rows = (
        {
            'slug': 'managed-install',
            'button_label': 'Managed install',
            'title': 'Managed install',
            'summary': 'A managed provide.',
            'sort_order': 240,
            'fact': 'Add the steps for a managed install here.',
        },
        {
            'slug': 'sogea-sim',
            'button_label': 'SOGEA SIM',
            'title': 'SOGEA SIM',
            'summary': 'A SOGEA SIM provide.',
            'sort_order': 250,
            'fact': 'Add the steps for a SOGEA SIM here.',
        },
    )
    for row in rows:
        if LineTestCard.objects.filter(slug=row['slug']).exists():
            continue
        card = LineTestCard.objects.create(
            slug=row['slug'],
            group='job_type',
            swatch='test-job',
            button_label=row['button_label'],
            title=row['title'],
            summary=row['summary'],
            sort_order=row['sort_order'],
        )
        LineTestFact.objects.create(
            card=card,
            label='What it is',
            body=row['fact'],
            sort_order=10,
        )


def remove_install_types(apps, schema_editor):
    apps.get_model('planner', 'LineTestCard').objects.filter(
        slug__in=['managed-install', 'sogea-sim'],
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0024_install_line_test'),
    ]

    operations = [
        migrations.RunPython(add_install_types, remove_install_types),
    ]
