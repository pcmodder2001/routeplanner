from django.db import migrations


def add_copper_field_guides(apps, schema_editor):
    from planner.line_help import COPPER_GUIDE_LIST, COPPER_GUIDE_SLUGS, LINE_TEST_DETAILS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    for row in LINE_TEST_DETAILS:
        if row['slug'] not in COPPER_GUIDE_SLUGS:
            continue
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

    copper = LineTestCard.objects.filter(slug='copper-repair').first()
    if copper is None:
        return

    existing = list(copper.facts.order_by('sort_order', 'id'))
    for fact in existing:
        body = (fact.body or '').replace('\r\n', '\n')
        if 'Finding a new copper E side' in body and 'Finding a spare pair from DP' in body:
            if fact.body != COPPER_GUIDE_LIST:
                fact.body = COPPER_GUIDE_LIST
                fact.save(update_fields=['body'])
            return

    next_order = (existing[-1].sort_order + 10) if existing else 10
    LineTestFact.objects.create(
        card=copper,
        label='Field guides',
        body=COPPER_GUIDE_LIST,
        sort_order=next_order,
    )


def remove_copper_field_guides(apps, schema_editor):
    from planner.line_help import COPPER_GUIDE_LIST, COPPER_GUIDE_SLUGS

    LineTestCard = apps.get_model('planner', 'LineTestCard')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    for fact in LineTestFact.objects.filter(card__slug='copper-repair'):
        if (fact.body or '').replace('\r\n', '\n').strip() == COPPER_GUIDE_LIST.strip():
            fact.delete()

    LineTestCard.objects.filter(slug__in=COPPER_GUIDE_SLUGS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0028_job_photo'),
    ]

    operations = [
        migrations.RunPython(add_copper_field_guides, remove_copper_field_guides),
    ]
