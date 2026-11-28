from django.db import migrations, models
import django.db.models.deletion


def seed_line_tests(apps, schema_editor):
    from planner.line_help import LINE_TEST_CARDS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')
    for row in LINE_TEST_CARDS:
        card = LineTestCard.objects.create(
            slug=row['slug'],
            group=row['group'],
            swatch=row['swatch'],
            button_label=row['button'],
            title=row['title'],
            summary=row['summary'],
            sort_order=row['sort_order'],
        )
        LineTestFact.objects.bulk_create([
            LineTestFact(
                card=card,
                label=label,
                body=body,
                sort_order=(index + 1) * 10,
            )
            for index, (label, body) in enumerate(row['facts'])
        ])


def clear_line_tests(apps, schema_editor):
    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestCard.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0022_contact_group'),
    ]

    operations = [
        migrations.CreateModel(
            name='LineTestCard',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.SlugField(max_length=40, unique=True)),
                ('group', models.CharField(choices=[('tests', 'Meter tests'), ('job_type', 'Job type'), ('on_job', 'On the job')], default='tests', max_length=20)),
                ('swatch', models.CharField(default='test-job', max_length=20)),
                ('button_label', models.CharField(max_length=80)),
                ('title', models.CharField(max_length=160)),
                ('summary', models.TextField(blank=True)),
                ('sort_order', models.PositiveIntegerField(default=0)),
            ],
            options={
                'ordering': ['sort_order', 'id'],
            },
        ),
        migrations.CreateModel(
            name='LineTestFact',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('label', models.CharField(max_length=80)),
                ('body', models.TextField()),
                ('sort_order', models.PositiveIntegerField(default=0)),
                ('card', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='facts', to='planner.linetestcard')),
            ],
            options={
                'ordering': ['sort_order', 'id'],
            },
        ),
        migrations.RunPython(seed_line_tests, clear_line_tests),
    ]
