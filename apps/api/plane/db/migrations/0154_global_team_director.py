"""Directors move to the global teamspaces: every project teamspace of one shares its director."""

from collections import Counter

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def directors_from_project_teamspaces(apps, schema_editor):
    """
    Each global teamspace takes the director its project teamspaces already have. When they disagree, the most
    common one wins (the most recently updated on a tie), and every project teamspace then follows it.
    """
    GlobalTeam = apps.get_model("db", "GlobalTeam")
    ProjectTeam = apps.get_model("db", "ProjectTeam")
    copied = conflicts = 0
    for global_team in GlobalTeam._base_manager.filter(deleted_at__isnull=True):
        teams = ProjectTeam._base_manager.filter(global_team=global_team, deleted_at__isnull=True)
        rows = list(teams.filter(director__isnull=False).order_by("-updated_at").values_list("director_id", flat=True))
        if not rows:
            continue
        counts = Counter(rows)
        if len(counts) > 1:
            conflicts += 1
        # most_common keeps first-seen order on ties, and rows run newest first
        director_id = counts.most_common(1)[0][0]
        GlobalTeam._base_manager.filter(pk=global_team.pk).update(director_id=director_id)
        copied += 1
        teams.update(director_id=director_id)
    print(f"\n  Directors copied to {copied} global teamspace(s); {conflicts} had project teamspaces that disagreed.")


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0153_page_version_commits"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="globalteam",
            name="director",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="directed_global_teams",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(directors_from_project_teamspaces, migrations.RunPython.noop),
    ]
