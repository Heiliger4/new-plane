from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0148_teamspace_move_and_intake_permissions"),
    ]

    operations = [
        migrations.AddField(
            model_name="page",
            name="shared_can_edit",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="projectteampage",
            name="shared_can_edit",
            field=models.BooleanField(default=True),
        ),
    ]
