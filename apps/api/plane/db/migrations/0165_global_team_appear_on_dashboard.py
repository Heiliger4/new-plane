from django.db import migrations, models


class Migration(migrations.Migration):
    """Teamspaces can be shown on the dashboard; every existing one starts switched off."""

    dependencies = [
        ("db", "0164_teamspace_work_items_open_as_a_board"),
    ]

    operations = [
        migrations.AddField(
            model_name="globalteam",
            name="appear_on_dashboard",
            field=models.BooleanField(default=False),
        ),
    ]
