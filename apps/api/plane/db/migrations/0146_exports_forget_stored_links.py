"""Exports no longer keep a 7-day download link: links are made on request (ExportDownloadEndpoint). Forget old ones."""

from django.db import migrations


def forget_links(apps, schema_editor):
    ExporterHistory = apps.get_model("db", "ExporterHistory")
    ExporterHistory.objects.exclude(url="").exclude(url__isnull=True).update(url="")


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0145_notification_settings_telegram"),
    ]

    operations = [
        # the links can't (and shouldn't) be brought back; going back leaves them empty
        migrations.RunPython(forget_links, migrations.RunPython.noop),
    ]
