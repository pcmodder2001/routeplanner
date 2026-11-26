import django.db.models.deletion
from django.db import migrations, models


def create_groups(apps, schema_editor):
    ContactGroup = apps.get_model('planner', 'ContactGroup')
    ContactGroup.objects.bulk_create([
        ContactGroup(name='CP numbers', sort_order=10),
        ContactGroup(name='Openreach numbers', sort_order=20),
        ContactGroup(name='Helpful numbers', sort_order=30),
        ContactGroup(name='Kelly Internal Numbers', sort_order=40),
    ])


def link_contacts(apps, schema_editor):
    ContactGroup = apps.get_model('planner', 'ContactGroup')
    DirectoryContact = apps.get_model('planner', 'DirectoryContact')
    mapping = {
        'cp': 'CP numbers',
        'openreach': 'Openreach numbers',
        'helpful': 'Helpful numbers',
    }
    by_name = {group.name: group.pk for group in ContactGroup.objects.all()}
    for code, name in mapping.items():
        DirectoryContact.objects.filter(group=code).update(group_link_id=by_name[name])


def unlink_contacts(apps, schema_editor):
    DirectoryContact = apps.get_model('planner', 'DirectoryContact')
    DirectoryContact.objects.update(group_link=None)


def remove_groups(apps, schema_editor):
    ContactGroup = apps.get_model('planner', 'ContactGroup')
    ContactGroup.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0021_directory_contact'),
    ]

    operations = [
        migrations.CreateModel(
            name='ContactGroup',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120, unique=True)),
                ('sort_order', models.PositiveIntegerField(default=0, help_text='Lower numbers appear first on the phones page.')),
            ],
            options={
                'ordering': ['sort_order', 'name', 'id'],
            },
        ),
        migrations.RunPython(create_groups, remove_groups),
        migrations.AddField(
            model_name='directorycontact',
            name='group_link',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='contacts',
                to='planner.contactgroup',
            ),
        ),
        migrations.RunPython(link_contacts, unlink_contacts),
        migrations.RemoveField(
            model_name='directorycontact',
            name='group',
        ),
        migrations.RenameField(
            model_name='directorycontact',
            old_name='group_link',
            new_name='group',
        ),
        migrations.AlterField(
            model_name='directorycontact',
            name='group',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='contacts',
                to='planner.contactgroup',
            ),
        ),
    ]
