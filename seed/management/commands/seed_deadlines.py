"""
Sample missed-deadline cases for a demonstration, built from the workspace's real teamspaces, people and work items:
cases waiting for the justification, the team lead, the director and the CTO, approved and rejected ones, one sent
back, late ones that escalated, and due date changes waiting for approval. The work items themselves are left as
they are, nobody is notified, and every sample is marked so `--clear` removes exactly these.

    python manage.py seed_deadlines --workspace eaglelion-system-technology
    python manage.py seed_deadlines --workspace eaglelion-system-technology --clear
"""

# Python imports
import random
from datetime import timedelta
from unittest import mock

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    DelayDecision,
    Issue,
    IssueAssignee,
    ProjectTeam,
    User,
    WorkItemDeadline,
    Workspace,
    WorkspaceDeadlineSetting,
)

# what marks the samples (the "case opened" step of a sample case, and a sample due date change's reason)
SAMPLE_CASE = "Sample case"
SAMPLE_CHANGE = "Sample change"

# what each sample case goes through
SCENARIOS = [
    "awaiting",
    "awaiting_late",
    "lead",
    "lead_late",
    "director",
    "cto",
    "approved",
    "approved",
    "rejected",
    "returned",
    "approved",
    "director",
]
JUSTIFICATIONS = [
    ("third_party", "The bank's sandbox API was down for three days; I switched to their mock and finished the rest."),
    ("blocked", "Blocked by the authentication change in the parent work item, which landed two days late."),
    ("scope_change", "The product owner added the reversal flow halfway through the sprint."),
    ("underestimated", "The migration touched far more records than estimated; the dry run alone took a day."),
    ("other", "I was out sick for two days and the hand-over notes were incomplete."),
    ("third_party", "We waited a week for the telecom partner to whitelist our IPs."),
]
APPROVALS = [
    "Confirmed with the partner; justified.",
    "Fair reason, and the rest was delivered on time.",
    "OK. Please flag blockers earlier next time.",
    "Agreed, the scope change was ours.",
]
RETURNS = ["Please add when the blocker was raised and who you told.", "Which part slipped? Add the dates."]
REJECTIONS = ["This was known at planning; the estimate should have been raised then."]


def _sample_cases(workspace):
    sample_ids = DelayDecision.objects.filter(
        case__workspace=workspace, decision="opened", comment__startswith=SAMPLE_CASE
    ).values("case_id")
    return DelayCase.objects.filter(id__in=sample_ids)


def _sample_changes(workspace):
    return WorkItemDeadline.objects.filter(workspace=workspace, reason__startswith=SAMPLE_CHANGE)


class Command(BaseCommand):
    help = "Add sample missed-deadline cases to a workspace for a demonstration (or remove them with --clear)"

    def add_arguments(self, parser):
        parser.add_argument("--workspace", required=True, help="Workspace slug")
        parser.add_argument("--clear", action="store_true", help="Remove the samples instead")
        parser.add_argument(
            "--no-enable",
            action="store_true",
            help="Leave deadline approvals as they are (by default they are switched on, from now)",
        )

    def handle(self, *args, **options):
        workspace = Workspace.objects.filter(slug=options["workspace"]).first()
        if workspace is None:
            raise CommandError(f"No workspace with slug {options['workspace']!r}")
        cases, changes = _sample_cases(workspace), _sample_changes(workspace)
        if options["clear"]:
            removed = cases.count()
            cases.delete()
            changes.delete()
            self.stdout.write(self.style.SUCCESS(f"Removed {removed} sample cases and their due date changes."))
            return
        cases.delete()
        changes.delete()

        pairs = self.pick_work(workspace)
        if not pairs:
            raise CommandError(
                "The workspace needs a project teamspace with a lead, members and work items assigned to them."
            )
        if not options["no_enable"]:
            setting, _ = WorkspaceDeadlineSetting.objects.get_or_create(workspace=workspace)
            if not setting.enabled:
                # from now: the samples are there, but no real work item opens a case for an old deadline
                setting.enabled, setting.enabled_at = True, timezone.now()
                setting.save()

        random.seed(workspace.id.int % 10_000)
        # nobody is notified about samples
        with (
            mock.patch("plane.utils.deadlines.notify.case_event"),
            mock.patch("plane.utils.deadlines.notify.deadline_change_requested"),
            transaction.atomic(),
        ):
            made = [
                self.make_case(workspace, issue, developer, scenario, index)
                for index, ((issue, developer), scenario) in enumerate(zip(pairs, SCENARIOS))
            ]
            made_changes = self.make_changes(workspace, pairs[len(SCENARIOS) :] or pairs)
        self.stdout.write(
            self.style.SUCCESS(
                f"Added {len([case for case in made if case])} sample cases and {made_changes} due date changes "
                f"to {workspace.slug}."
            )
        )

    def pick_work(self, workspace):
        """
        (work item, developer) pairs from teamspaces that have a lead: the developer is assigned to the work item. Taken
        in turns from each developer, so the samples spread over as many people as possible.
        """
        wanted = len(SCENARIOS) + 3
        queues = []
        teams = ProjectTeam.objects.filter(workspace=workspace, deleted_at__isnull=True).prefetch_related("leads")
        for team in teams:
            leads = {lead.id for lead in team.leads.all()}
            if not leads:
                continue
            members = User.objects.filter(
                project_team_memberships__team=team,
                project_team_memberships__deleted_at__isnull=True,
                is_active=True,
                is_bot=False,
            ).exclude(id__in=leads)
            for developer in members:
                issue_ids = IssueAssignee.objects.filter(
                    assignee=developer, project_id=team.project_id, deleted_at__isnull=True
                ).values("issue_id")
                issues = list(Issue.issue_objects.filter(id__in=issue_ids).select_related("project")[:wanted])
                if issues:
                    queues.append([(issue, developer) for issue in issues])
        random.Random(workspace.id.int % 10_000).shuffle(queues)
        pairs, used = [], set()
        while queues and len(pairs) < wanted:
            for queue in list(queues):
                if not queue:
                    queues.remove(queue)
                    continue
                issue, developer = queue.pop(0)
                if issue.id not in used:
                    used.add(issue.id)
                    pairs.append((issue, developer))
                if len(pairs) >= wanted:
                    break
        return pairs

    def make_case(self, workspace, issue, developer, scenario, index):
        from plane.utils.deadlines import cases

        today = timezone.localdate()
        missed = (
            issue.target_date if issue.target_date and issue.target_date < today else today - timedelta(days=3 + index)
        )
        case, created = cases.open_case(issue, developer, missed)
        if not created:
            return None
        DelayDecision.objects.filter(case=case, decision="opened").update(
            comment=f"{SAMPLE_CASE}: the deadline {missed:%d %b %Y} was missed"
        )
        steps = {
            "awaiting": [],
            "awaiting_late": [],
            "lead": ["submit"],
            "lead_late": ["submit"],
            "director": ["submit", "approve"],
            "cto": ["submit", "approve", "approve"],
            "approved": ["submit", "approve", "approve", "approve"],
            "rejected": ["submit", "approve", "reject"],
            "returned": ["submit", "return", "submit"],
        }[scenario]
        category, justification = JUSTIFICATIONS[index % len(JUSTIFICATIONS)]
        for step in steps:
            case.refresh_from_db()
            if not case.is_open:
                break
            if step == "submit":
                text = (
                    justification if case.return_count == 0 else f"{justification} It was raised in standup on day one."
                )
                cases.submit(case, developer, text, category)
                continue
            approver = self.approver_for(case)
            if approver is None:
                break
            comment = {"approve": random.choice(APPROVALS), "return": random.choice(RETURNS), "reject": REJECTIONS[0]}[
                step
            ]
            cases.decide(case, approver, step, comment)

        # spread the history over the past days, as if it happened then
        case.refresh_from_db()
        start = timezone.now() - timedelta(days=2 + len(steps) * 2 + index % 4, hours=index * 3)
        decisions = list(DelayDecision.objects.filter(case=case).order_by("created_at"))
        for position, decision in enumerate(decisions):
            DelayDecision.objects.filter(pk=decision.pk).update(
                created_at=start + timedelta(days=position * 2, hours=position)
            )
        last = start + timedelta(days=(len(decisions) - 1) * 2, hours=len(decisions) - 1)
        updates = {"created_at": start}
        if case.is_open:
            updates["step_started_at"] = last
            updates["step_due_at"] = last + timedelta(days=2)
            if scenario.endswith("_late"):
                updates["step_due_at"] = timezone.now() - timedelta(days=1)
        else:
            updates["closed_at"] = last
        if case.submitted_at:
            updates["submitted_at"] = start + timedelta(days=2, hours=1)
        DelayCase.objects.filter(pk=case.pk).update(**updates)
        if scenario.endswith("_late"):
            case.refresh_from_db()
            cases.refresh(case)
        return case

    @staticmethod
    def approver_for(case):
        ids = [user_id for user_id in case.current_approver_ids or [] if user_id != str(case.developer_id)]
        return User.objects.filter(id__in=ids).order_by("display_name").first()

    def make_changes(self, workspace, pairs):
        """A few due date changes by developers, waiting for their lead's approval."""
        made = 0
        today = timezone.localdate()
        for issue, developer in pairs[:3]:
            previous = issue.target_date or today + timedelta(days=2)
            WorkItemDeadline.objects.create(
                workspace=workspace,
                project_id=issue.project_id,
                issue=issue,
                issue_identifier=f"{issue.project.identifier}-{issue.sequence_id}",
                issue_name=issue.name[:512],
                previous_date=previous,
                target_date=previous + timedelta(days=5 + made * 2),
                requested_by=developer,
                reason=f"{SAMPLE_CHANGE}: needs more time for review",
                status=DeadlineChangeStatus.PENDING,
            )
            made += 1
        return made
