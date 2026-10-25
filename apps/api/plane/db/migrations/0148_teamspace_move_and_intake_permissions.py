from django.db import migrations, models


def scrum_decides_intake(apps, schema_editor):
    """Intake is decided by the Scrum teamspace (and admins), so switch it on for teamspaces named Scrum."""
    GlobalTeam = apps.get_model("db", "GlobalTeam")
    GlobalTeam.objects.filter(name__iexact="scrum").update(can_decide_intake=True)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0147_kpi_snapshot_global_team"),
    ]

    operations = [
        migrations.AddField(
            model_name="globalteam",
            name="can_move_work_items",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="globalteam",
            name="can_decide_intake",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(scrum_decides_intake, migrations.RunPython.noop),
    ]
