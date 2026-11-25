"""
Every project and teamspace role can hold several people: project leads, CTOs, Project Managers, default assignees
and teamspace leads become lists. Each keeps today's person; the project lead, default assignee and teamspace lead
fields stay as the first of their list (for code that reads one person), and the single CTO and Project Manager go.
"""

from django.conf import settings
from django.db import migrations, models

# (model, old single field, new list field)
COPIES = [
    ("Project", "project_lead", "project_leads"),
    ("Project", "default_assignee", "default_assignees"),
    ("Project", "cto", "ctos"),
    ("Project", "project_manager", "project_managers"),
    ("ProjectTeam", "lead", "leads"),
]


def copy_people(apps, schema_editor):
    for model_name, single, many in COPIES:
        model = apps.get_model("db", model_name)
        through = getattr(model, many).through
        owner = f"{model._meta.model_name}_id"
        rows = model._base_manager.exclude(**{f"{single}__isnull": True}).values_list("id", f"{single}_id")
        through.objects.bulk_create(
            [through(**{owner: row_id, "user_id": user_id}) for row_id, user_id in rows], ignore_conflicts=True
        )


def copy_back(apps, schema_editor):
    """Going back keeps one person per role."""
    for model_name, single, many in COPIES:
        model = apps.get_model("db", model_name)
        for row in model._base_manager.all():
            first = getattr(row, many).first()
            if first is not None:
                model._base_manager.filter(pk=row.pk).update(**{single: first})


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0170_teamspace_directors"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="project_leads",
            field=models.ManyToManyField(blank=True, related_name="led_projects", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="project",
            name="ctos",
            field=models.ManyToManyField(blank=True, related_name="cto_projects", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="project",
            name="project_managers",
            field=models.ManyToManyField(
                blank=True, related_name="project_manager_projects", to=settings.AUTH_USER_MODEL
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="default_assignees",
            field=models.ManyToManyField(
                blank=True, related_name="default_assignee_of_projects", to=settings.AUTH_USER_MODEL
            ),
        ),
        migrations.AddField(
            model_name="projectteam",
            name="leads",
            field=models.ManyToManyField(blank=True, related_name="leading_project_teams", to=settings.AUTH_USER_MODEL),
        ),
        migrations.RunPython(copy_people, copy_back),
        migrations.RemoveField(model_name="project", name="cto"),
        migrations.RemoveField(model_name="project", name="project_manager"),
    ]
