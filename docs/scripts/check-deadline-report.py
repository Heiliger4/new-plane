"""
Why didn't a daily missed-deadline report arrive? Prints, per workspace: whether today's report was sent, which
work items count as missed today, and who gets the report. Read-only.

    cd apps/api && python3 ../../infrastructure/vault/scripts/vault-run.py api -- \
        .venv/bin/python manage.py shell < ../../docs/scripts/check-deadline-report.py
"""

from plane.db.models import Notification, User, Workspace, WorkspaceDeadlineSetting
from plane.utils import notification_policy
from plane.utils.deadlines.daily_report import REPORT_HOUR, local_now, missed_on, recipients

for workspace in Workspace.objects.all():
    local = local_now(workspace)
    today = local.date()
    setting = WorkspaceDeadlineSetting.objects.filter(workspace=workspace).first()
    policy = notification_policy.policy_for(workspace.id)
    channels = [c for c in notification_policy.CHANNELS if policy[c].get(notification_policy.DEADLINE_REPORT, True)]
    issues = list(missed_on(workspace.id, today))
    print(f"\n== {workspace.slug} (time zone {workspace.timezone}, local time {local:%Y-%m-%d %H:%M})")
    print(f"   report hour reached: {local.hour >= REPORT_HOUR}; report_sent_on: {setting and setting.report_sent_on}")
    print(f"   channels on: {channels or 'NONE'}")
    print(f"   work items due today and not done: {len(issues)}")
    for issue in issues[:20]:
        print(f"     {issue.project.identifier}-{issue.sequence_id} {issue.name}")
    people = recipients(workspace.id, issues) if issues else {}
    emails = {str(i): e for i, e in User.objects.filter(id__in=list(people)).values_list("id", "email")}
    print(f"   would go to: {sorted(emails.get(i, i) for i in people)}")
    sent = Notification.objects.filter(workspace=workspace, entity_name="deadline_report").order_by("-created_at")
    print(f"   reports in the app so far: {sent.count()}; last: {sent.first() and sent.first().created_at}")
