from django.db import migrations


class Migration(migrations.Migration):
    """KPI task weights are replaced by the workspace estimate scale (0151 moved the tagged work items)."""

    dependencies = [
        ("db", "0151_workspace_estimate_scale"),
    ]

    operations = [
        migrations.DeleteModel(
            name="IssueTaskWeight",
        ),
        migrations.DeleteModel(
            name="KPITaskWeight",
        ),
    ]
