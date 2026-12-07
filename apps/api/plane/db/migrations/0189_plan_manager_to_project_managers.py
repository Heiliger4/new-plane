from django.db import migrations


def copy_plan_managers(apps, schema_editor):
    """A plan's PM becomes one of its project's Project Managers, where the PM now lives."""
    ProjectPlan = apps.get_model("db", "ProjectPlan")
    for plan in ProjectPlan.objects.filter(manager__isnull=False).select_related("project"):
        plan.project.project_managers.add(plan.manager_id)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0188_display_filters_unticked"),
    ]

    operations = [migrations.RunPython(copy_plan_managers, migrations.RunPython.noop)]
