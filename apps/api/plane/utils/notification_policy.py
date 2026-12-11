"""
Who gets notified about what. Two settings decide, both managed by workspace admins:

- the workspace policy: for each kind of event, whether in-app notifications, emails and/or Telegram messages are
  sent at all (Telegram: mentions only by default);
- each member's settings: which kinds of event that person is notified about (in-app and email).

A notification goes out on a channel only if both allow it. Everything is on by default.
"""

CATEGORIES = ("property_change", "state_change", "issue_completed", "comment", "mention")
CHANNELS = ("in_app", "email", "telegram")
# Missed deadlines and their approvals (plane.utils.deadlines): set in the workspace policy only, not per member,
# since approvers have to hear about what waits on them
DEADLINE = "deadline"
# the evening report of the day's missed deadlines (plane.utils.deadlines.daily_report): one notification a day, on
# every channel unless admins turn one off
DEADLINE_REPORT = "deadline_report"
# a defect or ticket assigned to someone (plane.qa.notify): set in the workspace policy only, on every channel
DEFECT = "defect"
# a team lead's or director's daily list of their teamspace's idle people (plane.utils.deadlines.daily_report)
IDLE_PEOPLE = "idle_people"
POLICY_CATEGORIES = (*CATEGORIES, DEADLINE, DEADLINE_REPORT, DEFECT, IDLE_PEOPLE)


def default_policy():
    policy = {channel: {category: True for category in POLICY_CATEGORIES} for channel in CHANNELS}
    # Telegram (for people who connected it): mentions, deadlines, the daily report, defects and idle people, until
    # admins add more
    policy["telegram"] = {
        category: category in ("mention", DEADLINE, DEADLINE_REPORT, DEFECT, IDLE_PEOPLE)
        for category in POLICY_CATEGORIES
    }
    return policy


def policy_for(workspace_id):
    """{"in_app": {category: bool}, "email": {category: bool}} for a workspace (all on when never set)."""
    from plane.db.models import WorkspaceNotificationSetting

    policy = default_policy()
    setting = WorkspaceNotificationSetting.objects.filter(workspace_id=workspace_id).first()
    if setting is not None:
        for channel in CHANNELS:
            stored = getattr(setting, channel) or {}
            for category in POLICY_CATEGORIES:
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
    if field == DEADLINE:
        return DEADLINE
    return "property_change"
