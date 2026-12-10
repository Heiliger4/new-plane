"""
A sample implementation plan for a project, built from its real modules, releases and people: the seven phases,
deliverables linked to modules, a release and picked work items (and manual ones), a baseline with slips and new
requirements, actions, dated updates, and three weeks of published status updates. Nobody is notified.

    python manage.py seed_project_plan --project CBESA
    python manage.py seed_project_plan --project CBESA --clear
"""

# Python imports
from datetime import date, datetime, time, timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import (
    Issue,
    Module,
    PlanAction,
    PlanDeliverable,
    PlanDeliverableScope,
    PlanRemark,
    PlanStatusUpdate,
    Project,
    ProjectMember,
    ProjectPlan,
    ProjectRelease,
)
from plane.utils.project_plan.plan import (
    ADDIS_ABABA,
    build_update_data,
    plan_for,
    refresh_status_view,
    week_start,
)

D = date.fromisoformat

# (phase, name, owner role, start, due, baseline due or None (same), after baseline, scope, manual %, pending,
#  remarks [(date, text)], actions [(title, owner role, due, done)])
DELIVERABLES = [
    (
        "Product & design",
        "Requirements and user journeys",
        "design",
        "2026-07-20",
        "2026-08-07",
        None,
        False,
        {},
        100,
        "",
        [("2026-08-07", "Signed off by the bank's product team.")],
        [],
    ),
    (
        "Product & design",
        "UI design: accounts, transfers and payments",
        "design",
        "2026-07-27",
        "2026-08-14",
        None,
        False,
        {},
        100,
        "",
        [("2026-08-14", "Final screens handed to the app team.")],
        [],
    ),
    (
        "UI implementation",
        "Super app shell and navigation",
        "app",
        "2026-08-10",
        "2026-09-04",
        None,
        False,
        {},
        100,
        "",
        [("2026-09-04", "Shell, login and navigation done on Android and iOS.")],
        [],
    ),
    (
        "API development",
        "Core banking and payments",
        "backend",
        "2026-08-17",
        "2026-10-04",
        None,
        False,
        {"modules": ["Core banking and payments"]},
        None,
        "",
        [("2026-10-04", "All core banking and payment APIs done.")],
        [],
    ),
    (
        "Integration",
        "Mini-app platform",
        "backend",
        "2026-09-14",
        "2026-10-11",
        None,
        False,
        {"modules": ["Mini-app platform"]},
        None,
        "",
        [("2026-10-11", "SDK and sandbox ready for partners.")],
        [],
    ),
    (
        "Integration",
        "Partner mini-app onboarding",
        "app",
        "2026-10-01",
        "2026-11-20",
        None,
        False,
        {},
        60,
        "Waiting for the partners' sandbox keys",
        [
            ("2026-11-12", "Two of five partners live in the sandbox."),
            ("2026-12-02", "Telebirr and the airline still have no sandbox keys."),
        ],
        [
            ("Chase the partners for sandbox keys", "pm", "2026-12-08", False),
            ("Onboard the two ready partners to staging", "app", "2026-12-11", False),
        ],
    ),
    (
        "Infrastructure",
        "Production environment and monitoring",
        "qa",
        "2026-09-21",
        "2026-10-24",
        None,
        False,
        {},
        100,
        "",
        [("2026-10-24", "Production cluster, backups and alerts in place.")],
        [],
    ),
    (
        "Quality assurance",
        "UAT and hardening",
        "qa",
        "2026-09-28",
        "2026-12-12",
        "2026-10-25",
        False,
        {"modules": ["UAT and hardening"]},
        None,
        "",
        [
            ("2026-10-25", "UAT extended: the bank asked for a second round."),
            ("2026-12-01", "Second round under way. Due date moved to Dec 12."),
        ],
        [
            ("Book the bank's UAT testers for the second round", "pm", "2026-11-20", True),
            ("Close the blocker defects from round one", "backend", "2026-12-09", False),
        ],
    ),
    (
        "Quality assurance",
        "Release candidate 1.0.0-rc1",
        "qa",
        "2026-09-28",
        "2026-10-10",
        None,
        False,
        {"releases": ["1.0.0-rc1"]},
        None,
        "",
        [("2026-10-10", "rc1 released to the bank's UAT environment.")],
        [],
    ),
    (
        "Quality assurance",
        "Security review and penetration test",
        "qa",
        "2026-10-12",
        "2026-11-15",
        None,
        False,
        {},
        70,
        "",
        [("2026-11-15", "External pen test done. 9 of 30 findings still open.")],
        [
            ("Fix the 3 high findings", "backend", "2026-12-04", False),
            ("Get the bank's security team to re-test", "pm", "2026-12-11", False),
        ],
    ),
    (
        "Change requests",
        "Production launch",
        "pm",
        "2026-10-26",
        "2026-11-08",
        None,
        True,
        {"modules": ["Production launch"], "releases": ["1.0.0 Production launch"]},
        None,
        "",
        [("2026-11-09", "Launch moved: waiting for UAT sign-off and the security re-test.")],
        [("Agree the new launch date with the bank", "pm", "2026-12-10", False)],
    ),
    (
        "Change requests",
        "BPS bill payments",
        "backend",
        "2026-11-16",
        "2026-12-20",
        None,
        True,
        {"modules": ["BPS"], "items": 3},
        None,
        "",
        [],
        [],
    ),
]

# who plays which part, by username or display name, else the project's first admin
PEOPLE = {
    "pm": ["samuel.getachew"],
    "design": ["meron.haile"],
    "app": ["ruth.mengistu"],
    "backend": ["natnael.worku"],
    "qa": ["selam.tesfaye"],
}
RISKS = {
    0: "1) UAT round two needs the bank's testers for another week. 2) Partner sandbox keys are still missing.",
    1: "1) Security re-test not booked. 2) Launch date depends on UAT sign-off.",
    2: "1) Launch is 4 weeks late: needs a new date from the bank. 2) 3 high security findings open. "
    "3) Telebirr and the airline have no sandbox keys.",
}


class Command(BaseCommand):
    help = "Seed a sample implementation plan for a project (from its real modules, releases and people)."

    def add_arguments(self, parser):
        parser.add_argument("--project", required=True, help="the project's identifier, e.g. CBESA")
        parser.add_argument("--workspace", help="the workspace slug, when the identifier is used in several")
        parser.add_argument("--clear", action="store_true", help="remove the project's plan instead")

    def handle(self, *args, **options):
        projects = Project.objects.filter(identifier=options["project"].upper())
        if options.get("workspace"):
            projects = projects.filter(workspace__slug=options["workspace"])
        if projects.count() != 1:
            raise CommandError(f"Found {projects.count()} projects with that identifier; pass --workspace.")
        project = projects.get()
        with transaction.atomic():
            for plan in ProjectPlan.all_objects.filter(project=project):
                plan.delete(soft=False)
            if options["clear"]:
                refresh_status_view()
                self.stdout.write(f"Removed the plan of {project.name}.")
                return
            self.seed(project)
        refresh_status_view()

    def person(self, project, role):
        members = ProjectMember.objects.filter(project=project, is_active=True).select_related("member")
        for username in PEOPLE[role]:
            member = members.filter(Q(member__username=username) | Q(member__display_name=username)).first()
            if member:
                return member.member
        return members.filter(role=20).order_by("created_at").first().member

    def at(self, day, hour=10):
        return timezone.make_aware(datetime.combine(D(day) if isinstance(day, str) else day, time(hour)), ADDIS_ABABA)

    def seed(self, project):
        people = {role: self.person(project, role) for role in PEOPLE}
        pm = people["pm"]
        project.plan_view = True
        project.save(update_fields=["plan_view"])
        plan = plan_for(project, create=True)
        # the plan's PM is the project's Project Manager
        project.project_managers.add(pm)
        phases = {phase.name: phase for phase in plan.phases.all()}
        modules = {module.name: module for module in Module.objects.filter(project=project)}
        releases = {release.name: release for release in ProjectRelease.objects.filter(project=project)}
        # work items in no module, for the picked-items example
        loose = list(
            Issue.issue_objects.filter(project=project, issue_module__isnull=True)
            .exclude(state__group__in=["completed", "cancelled", "triage"])
            .order_by("sequence_id")[:5]
        )

        made = []
        for index, spec in enumerate(DELIVERABLES):
            phase, name, owner, start, due, baseline_due, after, scope, manual, pending, remarks, actions = spec
            deliverable = PlanDeliverable.objects.create(
                plan=plan,
                phase=phases[phase],
                project=project,
                name=name,
                owner=people[owner],
                start_date=D(start),
                due_date=D(due),
                baseline_start_date=None if after else D(start),
                baseline_due_date=None if after else D(baseline_due or due),
                added_after_baseline=after,
                manual_progress=manual if not scope else None,
                pending_reason=pending,
                sort_order=(index + 1) * 1000,
                created_by=pm,
            )
            for module_name in scope.get("modules", []):
                if module_name in modules:
                    PlanDeliverableScope.objects.create(
                        deliverable=deliverable, module=modules[module_name], project=project
                    )
            for release_name in scope.get("releases", []):
                if release_name in releases:
                    PlanDeliverableScope.objects.create(
                        deliverable=deliverable, release=releases[release_name], project=project
                    )
            for issue in loose[: scope.get("items", 0)]:
                PlanDeliverableScope.objects.create(deliverable=deliverable, issue=issue, project=project)
            for day, text in remarks:
                remark = PlanRemark.objects.create(
                    deliverable=deliverable, text=text, project=project, created_by=people[owner]
                )
                PlanRemark.objects.filter(pk=remark.pk).update(created_at=self.at(day, 16))
            for order, (title, who, when, done) in enumerate(actions):
                PlanAction.objects.create(
                    deliverable=deliverable,
                    title=title,
                    assignee=people[who],
                    due_date=D(when),
                    done_at=self.at(when, 15) if done else None,
                    sort_order=(order + 1) * 1000,
                    project=project,
                    created_by=people[owner],
                )
            made.append(deliverable)
        plan.baseline_at = self.at("2026-08-10", 9)
        plan.baseline_by = pm
        plan.save(update_fields=["baseline_at", "baseline_by"])

        # three published weekly updates, older ones a little behind today's numbers
        this_week = week_start()
        previous = None
        weeks = [this_week - timedelta(days=7 * n) for n in (3, 2, 1)]
        for age, week in enumerate(weeks):
            behind = len(weeks) - age
            data = build_update_data(plan, previous)
            summary = data["summary"]
            summary["progress"] = max(summary["progress"] - 3 * behind, 0)
            summary["completed"] = max(summary["completed"] - (behind - 1), 0)
            summary["overdue"] = max(summary["overdue"] - (behind - 1), 0)
            health = "at_risk" if age < 2 else "off_track"
            update = PlanStatusUpdate.objects.create(
                plan=plan,
                project=project,
                week_start=week,
                status=PlanStatusUpdate.Status.PUBLISHED,
                health=health,
                suggested_health=summary["suggested_health"],
                risks=RISKS[age],
                data=data,
                published_at=self.at(week + timedelta(days=3), 17),
                published_by=pm,
                created_by=pm,
            )
            previous = update
        self.stdout.write(
            f"Seeded the plan of {project.name}: {len(made)} deliverables, {len(weeks)} weekly updates, PM "
            f"{pm.display_name}."
        )
