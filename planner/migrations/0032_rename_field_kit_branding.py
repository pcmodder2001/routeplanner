from django.db import migrations


OLD_GROUP = 'Openreach numbers'
NEW_GROUP = 'Network numbers'
OLD_HR = '- Openreach calls this an HR fault.'
NEW_HR = '- This is usually logged as an HR fault.'


def apply_branding(apps, schema_editor):
    ContactGroup = apps.get_model('planner', 'ContactGroup')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    group = ContactGroup.objects.filter(name=OLD_GROUP).first()
    if group is not None:
        # Avoid clashing if Network numbers already exists.
        existing = ContactGroup.objects.filter(name=NEW_GROUP).exclude(pk=group.pk).first()
        if existing is None:
            group.name = NEW_GROUP
            group.save(update_fields=['name'])
        else:
            # Move contacts onto the existing group, then drop the old name.
            group.contacts.update(group=existing)
            group.delete()

    for fact in LineTestFact.objects.filter(body__contains='Openreach'):
        body = fact.body or ''
        updated = body.replace(OLD_HR, NEW_HR)
        if updated != body:
            fact.body = updated
            fact.save(update_fields=['body'])


def revert_branding(apps, schema_editor):
    ContactGroup = apps.get_model('planner', 'ContactGroup')
    LineTestFact = apps.get_model('planner', 'LineTestFact')

    group = ContactGroup.objects.filter(name=NEW_GROUP).first()
    if group is not None and not ContactGroup.objects.filter(name=OLD_GROUP).exists():
        group.name = OLD_GROUP
        group.save(update_fields=['name'])

    for fact in LineTestFact.objects.filter(body__contains=NEW_HR):
        fact.body = (fact.body or '').replace(NEW_HR, OLD_HR)
        fact.save(update_fields=['body'])


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0031_fibre_e_side_guide'),
    ]

    operations = [
        migrations.RunPython(apply_branding, revert_branding),
    ]
