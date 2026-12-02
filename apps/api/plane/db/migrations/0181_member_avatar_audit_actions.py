from django.db import migrations, models


class Migration(migrations.Migration):
    """Workspace admins change or remove a member's profile picture: two new user audit actions (choices only)."""

    dependencies = [
        ("db", "0180_module_priority_and_labels"),
    ]

    operations = [
        migrations.AlterField(
            model_name="userauditlog",
            name="action",
            field=models.CharField(
                choices=[
                    ("USER_DIRECT_CREATED", "User Directly Created"),
                    ("PASSWORD_CHANGE_FORCED", "Password Change Forced"),
                    ("FORCED_PASSWORD_CHANGED", "Forced Password Changed"),
                    ("TELEGRAM_DISCONNECTED_BY_ADMIN", "Telegram Disconnected By Admin"),
                    ("PASSWORD_RESET_BY_ADMIN", "Password Reset By Admin"),
                    ("MEMBER_DETAILS_UPDATED", "Member Details Updated"),
                    ("MEMBER_SUSPENDED", "Member Suspended"),
                    ("MEMBER_REACTIVATED", "Member Reactivated"),
                    ("MEMBER_DELETED", "Member Deleted"),
                    ("MEMBER_AVATAR_CHANGED", "Member Avatar Changed"),
                    ("MEMBER_AVATAR_REMOVED", "Member Avatar Removed"),
                ],
                max_length=64,
            ),
        ),
    ]
