import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0146_exports_forget_stored_links"),
    ]

    operations = [
        migrations.AddField(
            model_name="kpiscoresnapshot",
            name="global_team",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="kpi_snapshots",
                to="db.globalteam",
            ),
        ),
    ]
