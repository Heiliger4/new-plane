"""
Seed the workflow for a project: the common feature steps, team labels, and four features at different points.

    python manage.py seed_workflow --project CBESA [--workspace slug] [--clear]

--clear removes the features this command made (and their steps' items) and the project's steps and labels first.
"""

# Third party imports
from crum import impersonate

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

# Module imports
from plane.db.models import (
    Issue,
    Project,
    ProjectMember,
    ProjectTeam,
    State,
    WorkflowStep,
    WorkflowStepItem,
    WorkflowTeamLabel,
)
from plane.utils.workflow import engine

CHAIN = [
    # name, teamspaces, starts after, can send back to, sending back needs a bug
    ("PRD", ["Product"], [], [], False),
    ("UI design", ["UI/UX"], ["PRD"], ["PRD"], False),
    ("Architecture", ["Backend"], ["PRD"], ["PRD"], False),
    ("Build", ["Frontend", "Mobile Dev", "Backend"], ["UI design", "Architecture"], ["UI design", "Architecture"], False),
    ("QA", ["QA"], ["Build"], ["Build"], True),
    ("Security", ["Security"], ["QA"], ["Build"], True),
    ("Deploy", ["Infra"], ["Security"], ["Build"], False),
]

LABELS = {
    "Product": {"In Progress": "PRD in progress", "Code Review": "PRD in review", "Done": "PRD Approved"},
    "UI/UX": {"In Progress": "Designing", "Code Review": "UI in review", "Done": "UI Approved"},
    "Backend": {"Code Review": "Ready for QA"},
    "Frontend": {"Code Review": "Ready for QA"},
    "Mobile Dev": {"Code Review": "Ready for QA"},
    "QA": {"Todo": "Test cases", "In Progress": "Testing", "Code Review": "Test cases in review", "Done": "QA Passed"},
    "Security": {"Todo": "Security Test Ready", "In Progress": "Security testing", "Done": "Security Approved"},
    "Infra": {
        "Todo": "Deploy ready",
        "In Progress": "Deploying",
        "Code Review": "Staging deployed",
        "Done": "Production Deployed",
    },
}

FEATURES = [
    "Bill payments",
    "Merchant QR payments",
    "Airtime top-up",
    "Loan request",
]


class Command(BaseCommand):
    help = "Seed the workflow (steps, team labels and features at different points) for one project."

    def add_arguments(self, parser):
        parser.add_argument("--project", required=True, help="Project identifier, e.g. CBESA")
        parser.add_argument("--workspace", help="Workspace slug, when the identifier is used in several")
        parser.add_argument("--clear", action="store_true", help="Remove what this command made first")

    def handle(self, *args, **options):
        projects = Project.objects.filter(identifier=options["project"])
        if options.get("workspace"):
            projects = projects.filter(workspace__slug=options["workspace"])
        if projects.count() != 1:
            raise CommandError("Name exactly one project (add --workspace if needed).")
        project = projects.get()
        admin = (
            ProjectMember.objects.filter(project=project, role=20, is_active=True)
            .filter(Q(member__username="samuel.getachew") | Q(member__display_name="samuel.getachew"))
            .select_related("member")
            .first()
        ) or ProjectMember.objects.filter(project=project, role=20, is_active=True).select_related("member").first()
        if not admin:
            raise CommandError("The project needs an admin.")
        actor = admin.member

        with impersonate(actor), transaction.atomic():
            if options["clear"]:
                self.clear(project)
            self.setup(project)
            self.features(project, actor)
        self.stdout.write(self.style.SUCCESS(f"Workflow seeded for {project.identifier}."))

    def clear(self, project):
        features = Issue.objects.filter(project=project, name__in=FEATURES, parent__isnull=True)
        items = WorkflowStepItem.objects.filter(feature__in=features)
        children = Issue.objects.filter(project=project, parent__in=features)
        children.exclude(id__in=items.values("issue_id")).delete()
        Issue.objects.filter(id__in=items.values("issue_id")).delete()
        items.delete()
        features.delete()
        WorkflowStep.objects.filter(project=project).delete()
        WorkflowTeamLabel.objects.filter(project=project).delete()

    def setup(self, project):
        if WorkflowStep.objects.filter(project=project).exists():
            raise CommandError("This project already has steps. Use --clear to start again.")
        teams = {team.name: team for team in ProjectTeam.objects.filter(project=project)}
        states = {state.name: state for state in State.objects.filter(project=project, is_triage=False)}
        steps = {}
        for index, (name, team_names, _, _, bug) in enumerate(CHAIN):
            step = WorkflowStep.objects.create(
                project=project, name=name, sequence=(index + 1) * 1000, send_back_needs_bug=bug
            )
            step.teams.set([teams[team] for team in team_names if team in teams])
            steps[name] = step
        for name, _, after, back, _ in CHAIN:
            steps[name].after.set([steps[other] for other in after])
            steps[name].send_back_to.set([steps[other] for other in back])
        for team, rows in LABELS.items():
            for state, label in rows.items():
                if team in teams and state in states:
                    WorkflowTeamLabel.objects.create(project=project, team=teams[team], state=states[state], label=label)
        Project.objects.filter(pk=project.pk).update(workflow_view=True)

    def features(self, project, actor):
        backlog = engine.state_for(project.id, engine.BACKLOG)
        review = State.objects.filter(project=project, name="Code Review").first()
        made = {}
        for name in FEATURES:
            feature = Issue.objects.create(project=project, name=name, state=backlog, priority="high")
            engine.add_steps(feature, actor.id)
            made[name] = feature

        def items(feature, step, team=None):
            rows = WorkflowStepItem.objects.filter(feature=feature, step__name=step).select_related("issue", "team")
            return [row for row in rows if team is None or (row.team and row.team.name == team)]

        def move(feature, step, group, team=None, state=None):
            for row in items(feature, step, team):
                issue = Issue.objects.get(pk=row.issue_id)
                issue.state = state or engine.state_for(project.id, group)
                issue.save()

        done = engine.COMPLETED
        # Bill payments: built, QA found a bug and sent the Frontend item back
        bills = made["Bill payments"]
        for step in ["PRD", "UI design", "Architecture", "Build"]:
            move(bills, step, done)
        move(bills, "QA", engine.STARTED)
        qa = items(bills, "QA")[0]
        frontend = items(bills, "Build", "Frontend")[0]
        engine.send_back(
            qa,
            [frontend.issue_id],
            "The receipt shows the amount before fees, so it doesn't match the debit.",
            actor.id,
            bug_name="Receipt amount excludes fees",
        )

        # Merchant QR: PRD and Architecture done, the UI is in review
        qr = made["Merchant QR payments"]
        move(qr, "PRD", done)
        move(qr, "Architecture", done)
        move(qr, "UI design", engine.STARTED, state=review)

        # Airtime top-up: through QA, Security is testing
        airtime = made["Airtime top-up"]
        for step in ["PRD", "UI design", "Architecture", "Build", "QA"]:
            move(airtime, step, done)
        move(airtime, "Security", engine.STARTED)

        # Loan request: just got its steps; the PRD is being written
        move(made["Loan request"], "PRD", engine.STARTED)
