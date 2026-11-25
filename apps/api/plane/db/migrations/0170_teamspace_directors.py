"""A teamspace can have several directors, and one person can direct several: the single director becomes a list."""

from django.conf import settings
from django.db import migrations, models


def copy_directors(apps, schema_editor):
    """Each teamspace keeps its director, now as the first of its directors."""
    for model_name in ("GlobalTeam", "ProjectTeam"):
        model = apps.get_model("db", model_name)
        through = model.directors.through
        rows = model.objects.exclude(director__isnull=True).values_list("id", "director_id")
        field = f"{model._meta.model_name}_id"
        through.objects.bulk_create(
            [through(**{field: team_id, "user_id": user_id}) for team_id, user_id in rows], ignore_conflicts=True
        )


def copy_back(apps, schema_editor):
    """Going back keeps one director per teamspace."""
    for model_name in ("GlobalTeam", "ProjectTeam"):
        model = apps.get_model("db", model_name)
        for team in model.objects.all():
            first = team.directors.first()
            if first is not None:
                model.objects.filter(pk=team.pk).update(director=first)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0169_project_cto_and_project_manager"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="globalteam",
            name="directors",
            field=models.ManyToManyField(
                blank=True, related_name="directing_global_teams", to=settings.AUTH_USER_MODEL
            ),
        ),
        migrations.AddField(
            model_name="projectteam",
            name="directors",
            field=models.ManyToManyField(
                blank=True, related_name="directing_project_teams", to=settings.AUTH_USER_MODEL
            ),
        ),
        migrations.RunPython(copy_directors, copy_back),
        migrations.RemoveField(model_name="globalteam", name="director"),
        migrations.RemoveField(model_name="projectteam", name="director"),
    ]
