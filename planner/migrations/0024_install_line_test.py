from django.db import migrations


def add_install_card(apps, schema_editor):
    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    if LineTestCard.objects.filter(slug='install').exists():
        return
    card = LineTestCard.objects.create(
        slug='install',
        group='job_type',
        swatch='test-job',
        button_label='Install',
        title='Install',
        summary='A provide, rather than a repair.',
        sort_order=230,
    )
    LineTestFact.objects.create(
        card=card,
        label='What it is',
        body='Add the steps for an install here.',
        sort_order=10,
    )


def remove_install_card(apps, schema_editor):
    apps.get_model('planner', 'LineTestCard').objects.filter(slug='install').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0023_line_test_card'),
    ]

    operations = [
        migrations.RunPython(add_install_card, remove_install_card),
    ]
