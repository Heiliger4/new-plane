from django.db import migrations, models


def copy_team(apps, schema_editor):
    """Each bug's teamspace becomes the first of its teamspaces."""
    QaBug = apps.get_model("db", "QaBug")
    Through = QaBug.teams.through
    Through.objects.bulk_create(
        [
            Through(qabug_id=bug_id, globalteam_id=team_id)
            for bug_id, team_id in QaBug.objects.filter(team__isnull=False).values_list("id", "team_id")
        ],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0189_plan_manager_to_project_managers"),
    ]

    operations = [
        migrations.AddField(
            model_name="qabug",
            name="teams",
            field=models.ManyToManyField(blank=True, related_name="qa_assigned_bugs", to="db.globalteam"),
        ),
        migrations.RunPython(copy_team, migrations.RunPython.noop),
    ]
