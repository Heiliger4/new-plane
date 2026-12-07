# Local only: delay cases across the 3 projects, and unanswered invites, so Approvals and the dashboard's "waiting" show data.
from datetime import timedelta
import plane.utils.deadlines.notify as notify
notify.case_event = lambda *a, **k: None  # no emails, Telegram or in-app noise
from django.db import transaction
from plane.db.models import *
from plane.utils.deadlines import cases as flow
from plane.utils.deadlines.settings import today

ws = Workspace.objects.get(slug="eaglelion-tech")
admins = [User.objects.get(email=e) for e in ("kiduspaulos@eaglelionsystems.com", "dashboard-check@example.test")]
admin_ids = [str(a.id) for a in admins]
reasons = [
    ("blocked", "Blocked by the payments API change; it landed late."),
    ("third_party", "Waiting on the vendor's sandbox credentials."),
    ("underestimated", "The migration touched more screens than estimated."),
    ("scope_change", "The product team added the offline mode mid-sprint."),
]
# per project: how many cases end where (open & waiting on the admins, waiting on the developer, approved, rejected)
plan = ["waiting", "waiting", "waiting", "justify", "approved", "rejected"]
made = []
for n_project, project in enumerate(Project.objects.filter(workspace=ws, archived_at__isnull=True).order_by("name")):
    rows = (
        IssueAssignee.objects.filter(project=project, deleted_at__isnull=True, issue__deleted_at__isnull=True,
                                     issue__state__group__in=["backlog", "unstarted", "started"])
        .exclude(assignee__in=admins).select_related("issue", "assignee").order_by("issue__sequence_id")
    )
    seen = set()
    picked = []
    for row in rows:
        if row.issue_id in seen:
            continue
        seen.add(row.issue_id)
        picked.append(row)
        if len(picked) == len(plan) - n_project:  # 6, 5, 4 cases: projects differ
            break
    for i, (row, outcome) in enumerate(zip(picked, plan)):
        missed = today() - timedelta(days=2 + 3 * i + n_project)
        case, created = flow.open_case(row.issue, row.assignee, missed)
        if not created:
            continue
        if outcome != "justify":
            category, text = reasons[i % len(reasons)]
            err = flow.submit(case, row.assignee, text, category, today() + timedelta(days=7 + i))
            assert err is None, err
            case.refresh_from_db()
            # route it to the workspace admins too, as an escalated step would
            case.current_approver_ids = sorted(set(case.current_approver_ids or []) | set(admin_ids))
            case.save(update_fields=["current_approver_ids"])
        if outcome in ("approved", "rejected"):
            err = flow.decide(case, admins[0], outcome[:-1] if outcome == "approved" else "reject",
                              "Fine, keep the new date." if outcome == "approved" else "Not a valid reason; finish it this week.")
            if err:
                print("decide:", err)
        case.refresh_from_db()
        made.append(case)
        print(project.name, case.issue_identifier, case.developer_name, "->", case.status)

for i, email in enumerate(["selam.tesfaye@example.test", "abel.mekonnen@example.test", "rahel.gizaw@example.test"]):
    WorkspaceMemberInvite.objects.get_or_create(workspace=ws, email=email, defaults={"role": 15, "token": f"seed-{i}-local"})
print("cases", len(made), "invites", WorkspaceMemberInvite.objects.filter(workspace=ws, accepted=False).count())
