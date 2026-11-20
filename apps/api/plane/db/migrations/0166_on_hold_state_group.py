"""
A new "On Hold" state group (paused work, still counted as open) between Started and Completed. Every project gets its
three states, as new projects do: Internal On Hold, 3rd Party On Hold and Parked. A project that already has a state
with one of those names keeps it as it is and doesn't get a second one.
"""

from django.db import migrations, models
from django.template.defaultfilters import slugify

ON_HOLD_STATES = [
    {"name": "Internal On Hold", "color": "#A855F7", "sequence": 40000},
    {"name": "3rd Party On Hold", "color": "#8B5CF6", "sequence": 41000},
    {"name": "Parked", "color": "#7C6FA0", "sequence": 42000},
]


def add_on_hold_states(apps, schema_editor):
    Project = apps.get_model("db", "Project")
    State = apps.get_model("db", "State")
    taken = set()
    for project_id, name in State._base_manager.filter(deleted_at__isnull=True).values_list("project_id", "name"):
        taken.add((project_id, name.lower()))
    State._base_manager.bulk_create(
        [
            State(
                name=state["name"],
                slug=slugify(state["name"]),
                color=state["color"],
                sequence=state["sequence"],
                group="on_hold",
                project_id=project_id,
                workspace_id=workspace_id,
            )
            for project_id, workspace_id in Project._base_manager.filter(deleted_at__isnull=True).values_list(
                "id", "workspace_id"
            )
            for state in ON_HOLD_STATES
            if (project_id, state["name"].lower()) not in taken
        ],
        batch_size=500,
    )


def remove_on_hold_states(apps, schema_editor):
    """Going back: work items in an On Hold state can't keep it, so only the states nobody uses are removed."""
    State = apps.get_model("db", "State")
    Issue = apps.get_model("db", "Issue")
    in_use = Issue._base_manager.filter(state__group="on_hold").values("state_id")
    State._base_manager.filter(group="on_hold").exclude(id__in=in_use).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0165_global_team_appear_on_dashboard"),
    ]

    operations = [
        migrations.AlterField(
            model_name="state",
            name="group",
            field=models.CharField(
                choices=[
                    ("backlog", "Backlog"),
                    ("unstarted", "Unstarted"),
                    ("started", "Started"),
                    ("completed", "Completed"),
                    ("cancelled", "Cancelled"),
                    ("on_hold", "On Hold"),
                    ("triage", "Triage"),
                ],
                default="backlog",
                max_length=20,
            ),
        ),
        migrations.RunPython(add_on_hold_states, remove_on_hold_states),
    ]
