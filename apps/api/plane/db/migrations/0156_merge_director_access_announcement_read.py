"""Joins the director-access migration (main) with ngrok-tunnel's announcement-read branch."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0155_director_project_access"),
        ("db", "0155_merge_global_team_director_announcement_read"),
    ]

    operations = []
