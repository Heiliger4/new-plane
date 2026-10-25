"""
Who gets notified about what. Two settings decide, both managed by workspace admins:

- the workspace policy: for each kind of event, whether in-app notifications, emails and/or Telegram messages are
  sent at all (Telegram: mentions only by default);
- each member's settings: which kinds of event that person is notified about (in-app and email).

A notification goes out on a channel only if both allow it. Everything is on by default.
"""

CATEGORIES = ("property_change", "state_change", "issue_completed", "comment", "mention")
CHANNELS = ("in_app", "email", "telegram")


def default_policy():
    policy = {channel: {category: True for category in CATEGORIES} for channel in CHANNELS}
    # Telegram (for people who connected it): mentions only, until admins choose more
    policy["telegram"] = {category: category == "mention" for category in CATEGORIES}
    return policy


def policy_for(workspace_id):
    """{"in_app": {category: bool}, "email": {category: bool}} for a workspace (all on when never set)."""
    from plane.db.models import WorkspaceNotificationSetting

    policy = default_policy()
    setting = WorkspaceNotificationSetting.objects.filter(workspace_id=workspace_id).first()
    if setting is not None:
        for channel in CHANNELS:
            stored = getattr(setting, channel) or {}
            for category in CATEGORIES:
                if isinstance(stored.get(category), bool):
                    policy[channel][category] = stored[category]
    return policy


def preferences_for(user_id):
    """{category: bool} for a person (all on when they have no settings yet)."""
    from plane.db.models import UserNotificationPreference

    preference = UserNotificationPreference.objects.filter(user_id=user_id).first()
    if preference is None:
        return {category: True for category in CATEGORIES}
    return {category: bool(getattr(preference, category)) for category in CATEGORIES}


def allows(policy, preferences, channel, category):
    return bool(policy[channel].get(category, True) and preferences.get(category, True))


def category_of(field, new_state_completed=False):
    """The kind of event an activity on a work item is."""
    if field == "state":
        return "issue_completed" if new_state_completed else "state_change"
    if field == "comment":
        return "comment"
    if field == "mention":
        return "mention"
    return "property_change"
