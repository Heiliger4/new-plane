"""Joins two migrations made side by side: directors on global teamspaces and read announcements."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0154_global_team_director"),
        ("db", "0154_workspace_announcement_read"),
    ]

    operations = []
