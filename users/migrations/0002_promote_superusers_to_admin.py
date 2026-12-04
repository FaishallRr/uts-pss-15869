from django.db import migrations


def promote_superusers_to_admin(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.using(schema_editor.connection.alias).filter(
        is_superuser=True
    ).update(role="ADMIN")


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            promote_superusers_to_admin,
            migrations.RunPython.noop,
        ),
    ]
