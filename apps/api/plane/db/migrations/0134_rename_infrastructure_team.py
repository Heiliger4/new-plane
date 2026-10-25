from django.db import migrations


def rename(apps, schema_editor):
    """The standard "Infrastructure" teamspace is called "Infra"; its project teamspaces follow the name."""
    GlobalTeam = apps.get_model("db", "GlobalTeam")
    ProjectTeam = apps.get_model("db", "ProjectTeam")
    for team in GlobalTeam.objects.filter(name="Infrastructure", deleted_at__isnull=True):
        if GlobalTeam.objects.filter(
            workspace_id=team.workspace_id, name__iexact="Infra", deleted_at__isnull=True
        ).exists():
            continue
        team.name = "Infra"
        team.save(update_fields=["name"])
        ProjectTeam.objects.filter(global_team=team).update(name="Infra")


class Migration(migrations.Migration):
    dependencies = [("db", "0133_global_team_kpi_template")]

    operations = [migrations.RunPython(rename, migrations.RunPython.noop)]
