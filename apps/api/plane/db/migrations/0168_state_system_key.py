"""
The three On Hold states (0166) become built-in: they get a system_key, which the dashboard will use to find them,
and can then be reordered but not changed or deleted. A project's state is only marked when it is still exactly the
one 0166 made: its name and in the On Hold group.
"""

from django.db import migrations, models
from django.db.models import Q

SYSTEM_KEYS = {
    "Internal On Hold": "internal_on_hold",
    "3rd Party On Hold": "third_party_on_hold",
    "Parked": "parked",
}


def mark_built_in(apps, schema_editor):
    State = apps.get_model("db", "State")
    for name, key in SYSTEM_KEYS.items():
        State._base_manager.filter(name=name, group="on_hold", deleted_at__isnull=True).update(system_key=key)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0167_project_state_group_order"),
    ]

    operations = [
        migrations.AddField(
            model_name="state",
            name="system_key",
            field=models.CharField(blank=True, max_length=40, null=True),
        ),
        migrations.RunPython(mark_built_in, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="state",
            constraint=models.UniqueConstraint(
                condition=Q(deleted_at__isnull=True, system_key__isnull=False),
                fields=("project", "system_key"),
                name="state_unique_system_key_project_when_deleted_at_null",
            ),
        ),
    ]
