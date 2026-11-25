"""
Seed two demo workspaces through the app's own API: EagleLion System Technology (CBE Super App near launch, CBE
Connect mid-development, TeleTV in early planning) and a deliberately partial Star Pay.

Every record is made by calling the same endpoints the web app calls, as the person who would do it there (the
workspace owner adds people and projects, product owners file work, engineers move their own work, Scrum masters run
sprints), so the API's validation, permission checks, activity history and side effects all apply and everything can
be managed in the UI afterwards. Safe to run again: anything that already exists is left as it is.

New demo accounts get a temporary password, written to seed/credentials.md (local only, see seed/lib/credentials.py),
and must change it at first sign-in:

    ./seed/run.sh demo
"""

# Python imports
from datetime import datetime, timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

# Third party imports
from crum import impersonate
from rest_framework.test import APIClient

# Module imports
from plane.db.models import (
    Cycle,
    EstimatePoint,
    GlobalTeam,
    Issue,
    IssueComment,
    IssueLink,
    IssueRelation,
    Label,
    Module,
    Page,
    Project,
    ProjectMember,
    ProjectRelease,
    ProjectReleaseIssue,
    ProjectTeam,
    State,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceMemberInvite,
    WorkspaceRole,
)
from plane.db.models.state import StateGroup
from plane.utils.timezone_converter import convert_to_utc

from seed.data import demo_workspaces as data
from seed.lib.credentials import Credentials
from seed.lib.demo_performance import DemoPerformanceMixin

FINISHED_GROUPS = (StateGroup.COMPLETED.value, StateGroup.CANCELLED.value)
MOVED_GROUPS = (StateGroup.STARTED.value, *FINISHED_GROUPS)


class Command(DemoPerformanceMixin, BaseCommand):
    help = "Seed the EagleLion System Technology and Star Pay demo workspaces through the app's API."

    def add_arguments(self, parser):
        parser.add_argument(
            "--no-media",
            action="store_true",
            help="Skip profile pictures and award pictures (they need object storage and, for photos, internet).",
        )

    def handle(self, *args, **options):
        workspaces = (data.EAGLELION, data.STAR_PAY)
        self.check_data(workspaces)
        self.owner = User.objects.filter(email=data.OWNER_EMAIL, is_active=True).first()
        if self.owner is None:
            raise CommandError(
                f"{data.OWNER_EMAIL} has no active account: set up the instance in Super Admin first."
            )
        self.users = {"kidus": self.owner}
        self.clients = {}
        self.stats = {}
        today = timezone.localdate()
        self.today = today
        self.anchor = today - timedelta(days=today.weekday())

        self.credentials = Credentials()
        seeded = []
        try:
            for spec in workspaces:
                workspace = self.seed_workspace(spec)
                for project_spec in spec["projects"]:
                    self.seed_project(workspace, project_spec)
                seeded.append((workspace, spec))
        finally:
            # the accounts made so far keep their passwords, even when a later step fails
            self.credentials.save()

        # profile pictures, the Employee of the Month spotlight, ratings and the KPI scores they produce
        if not options["no_media"]:
            self.seed_pictures(
                [person for spec in workspaces for person in spec["people"]]
            )
        for workspace, spec in seeded:
            self.tidy_departments(workspace, spec["owner_department"])
            if not options["no_media"]:
                self.seed_award_images(workspace)
            self.seed_performance(workspace, spec)

        for name, (created, existing) in sorted(self.stats.items()):
            self.stdout.write(
                f"  {name:<24} created {created:>3}  existing {existing:>3}"
            )
        self.stdout.write(self.style.SUCCESS("Demo workspaces seeded."))

    # ------------------------------------------------------------------------------------------------- helpers
    def check_data(self, workspaces):
        """Every reference in the dataset resolves, so a typo fails before anything is created."""
        default_states = {"Backlog", "Todo", "In Progress", "Done", "Cancelled"}
        people = {"kidus"}
        for spec in workspaces:
            people |= {data.key(first_name) for first_name, *_ in spec["people"]}
        problems = []
        for spec in workspaces:
            departments = {name for name, *_ in spec["departments"]} | {
                "Frontend",
                "Backend",
                "Infra",
                "DBA",
                "Scrum",
            }
            roles = {key for key, *_ in spec["roles"]} | {
                "admin",
                "ceo",
                "member",
                "director",
            }
            for first_name, _last, _title, department, role_key in spec["people"]:
                if department not in departments or role_key not in roles:
                    problems.append(
                        f"{first_name}: department {department!r} or role {role_key!r}"
                    )
            for project in spec["projects"]:
                name = project["identifier"]
                members = {k for k, _ in project["members"]}
                states = default_states | {
                    state for state, *_ in project["extra_states"]
                }
                sprints = {key for key, *_ in project["sprints"]}
                modules = {module for module, *_ in project["modules"]}
                keys = []
                for entry in project["items"]:
                    where = f"{name} {entry['key']}"
                    if entry["state"] not in states:
                        problems.append(f"{where}: state {entry['state']}")
                    problems += [
                        f"{where}: label {x}"
                        for x in entry["labels"]
                        if x not in project["labels"]
                    ]
                    problems += [
                        f"{where}: assignee {x}"
                        for x in entry["assignees"]
                        if x not in members
                    ]
                    for field, allowed in (
                        ("sprint", sprints),
                        ("module", modules),
                        ("parent", keys),
                    ):
                        if entry[field] is not None and entry[field] not in allowed:
                            problems.append(f"{where}: {field} {entry[field]}")
                    for field in ("by", "mover"):
                        if entry[field] is not None and entry[field] not in members:
                            problems.append(f"{where}: {field} {entry[field]}")
                    keys.append(entry["key"])
                for issue, _relation, related in project["relations"]:
                    problems += [
                        f"{name}: relation to {x}"
                        for x in (issue, related)
                        if x not in keys
                    ]
                for issue, author, _text in project["comments"]:
                    if issue not in keys or author not in members:
                        problems.append(f"{name}: comment by {author} on {issue}")
                for release in project["releases"]:
                    problems += [
                        f"{name}: release work item {x}"
                        for x in release[-1]
                        if x not in keys
                    ]
                for module in project["modules"]:
                    if module[2] not in members:
                        problems.append(f"{name}: module lead {module[2]}")
                for _page, owner, _html in project["pages"]:
                    if owner not in members:
                        problems.append(f"{name}: page owner {owner}")
                problems += [
                    f"{name}: member {k}"
                    for k in members | {project["lead"]}
                    if k not in people
                ]
        if problems:
            raise CommandError(
                "The seed data doesn't add up:\n  " + "\n  ".join(problems)
            )

    def track(self, name, created):
        made, found = self.stats.get(name, (0, 0))
        self.stats[name] = (made + int(created), found + int(not created))

    def api(self, actor, method, path, payload=None, ok=(200, 201, 204)):
        """Call the app's API as `actor`, exactly as the web app does for a signed-in person."""
        client = self.clients.get(actor.id)
        if client is None:
            # the user agent marks what the app logs about these calls as seed data (seed_cleanup removes it)
            client = APIClient(SERVER_NAME="localhost", HTTP_USER_AGENT=data.SEED_AGENT)
            client.force_authenticate(user=actor)
            self.clients[actor.id] = client
        url = f"/api/{path}"
        with impersonate(actor):
            response = getattr(client, method)(url, payload, format="json")
        if response.status_code not in ok:
            body = response.content.decode(errors="replace")[:600]
            raise CommandError(
                f"{method.upper()} {url} as {actor.email} -> {response.status_code}: {body}"
            )
        return response.json() if response.content else None

    def day(self, offset):
        return None if offset is None else self.anchor + timedelta(days=offset)

    def moment(self, offset, end_of_day=False):
        value = datetime.combine(
            self.day(offset), datetime.max.time() if end_of_day else datetime.min.time()
        )
        return timezone.make_aware(value.replace(microsecond=0))

    def iso(self, offset):
        value = self.day(offset)
        return value.isoformat() if value else None

    # ------------------------------------------------------------------------------------------------ workspace
    def seed_workspace(self, spec):
        slug = spec["slug"]
        workspace = Workspace.objects.filter(slug=slug).first()
        if workspace is not None and workspace.owner_id != self.owner.id:
            raise CommandError(
                f"The workspace slug {slug} belongs to someone else; not touching it."
            )
        self.track("Workspace", workspace is None)
        if workspace is None:
            # Super Admin's "Create workspace" (instance admins), which works even when workspace creation is
            # turned off for everyone else
            self.api(
                self.owner,
                "post",
                "instances/workspaces/",
                {
                    "name": spec["name"],
                    "slug": slug,
                    "organization_size": spec["organization_size"],
                },
            )
            workspace = Workspace.objects.get(slug=slug)

        # listing the roles creates the built-in ones (Admin, C-Suite, Member, Director, Guest) the first time
        self.api(self.owner, "get", f"workspaces/{slug}/roles/")
        for key, name, description, base_role, permissions in spec["roles"]:
            exists = WorkspaceRole.objects.filter(workspace=workspace, key=key).exists()
            if not exists:
                self.api(
                    self.owner,
                    "post",
                    f"workspaces/{slug}/roles/",
                    {
                        "key": key,
                        "name": name,
                        "description": description,
                        "base_role": base_role,
                        "permissions": permissions,
                    },
                )
            self.track("WorkspaceRole", not exists)

        for name, description, can_create, can_move in spec["departments"]:
            exists = GlobalTeam.objects.filter(
                workspace=workspace, name__iexact=name
            ).exists()
            if not exists:
                self.api(
                    self.owner,
                    "post",
                    f"workspaces/{slug}/global-teams/",
                    {
                        "name": name,
                        "description": description,
                        "can_create_work_items": can_create,
                        "can_move_work_items": can_move,
                    },
                )
            self.track("Department", not exists)

        for first_name, last_name, _title, department, role_key in spec["people"]:
            self.seed_person(workspace, first_name, last_name, department, role_key)
        for person_key, role in spec.get("invited", []):
            self.invite(workspace, self.users[person_key], role)

        for person_key, department in spec["directs"].items():
            team = GlobalTeam.objects.get(workspace=workspace, name__iexact=department)
            director = self.users[person_key]
            current = {str(user_id) for user_id in team.directors.values_list("id", flat=True)}
            if str(director.id) not in current:
                self.api(
                    self.owner,
                    "patch",
                    f"workspaces/{slug}/kpi/directors/{team.id}/",
                    {"director_ids": sorted(current | {str(director.id)})},
                )
            self.track("Director", str(director.id) not in current)
        return workspace

    def seed_person(self, workspace, first_name, last_name, department, role_key):
        address = data.email(first_name, last_name)
        user = User.objects.filter(email=address).first()
        role = WorkspaceRole.objects.get(workspace=workspace, key=role_key)
        team = GlobalTeam.objects.get(workspace=workspace, name__iexact=department)
        if user is None:
            password = self.credentials.password(
                address, f"{first_name} {last_name}", workspace.slug, role.name
            )
            self.api(
                self.owner,
                "post",
                f"workspaces/{workspace.slug}/members/create-user/",
                {
                    "email": address,
                    "first_name": first_name,
                    "last_name": last_name,
                    "password": password,
                    "role_id": str(role.id),
                    "global_team_id": str(team.id),
                    "send_welcome_email": False,
                },
            )
            user = User.objects.get(email=address)
            self.track("Account", True)
        else:
            self.track("Account", False)
            self.credentials.add_workspace(address, workspace.slug)
            if not WorkspaceMember.objects.filter(
                workspace=workspace, member=user, is_active=True
            ).exists():
                self.invite(workspace, user, role.base_role, team, role)
        self.users[data.key(first_name)] = user

    def invite(self, workspace, user, role, team=None, named_role=None):
        """An existing account joins through the normal invitation, accepted by the person in the app."""
        self.credentials.add_workspace(user.email, workspace.slug)
        if WorkspaceMember.objects.filter(
            workspace=workspace, member=user, is_active=True
        ).exists():
            self.track("Invitation", False)
            return
        invitation = WorkspaceMemberInvite.objects.filter(
            workspace=workspace, email=user.email
        ).first()
        if invitation is None:
            entry = {"email": user.email, "role": role}
            if team is not None:
                entry["global_team_id"] = str(team.id)
            self.api(
                self.owner,
                "post",
                f"workspaces/{workspace.slug}/invitations/",
                {"emails": [entry]},
            )
            invitation = WorkspaceMemberInvite.objects.get(
                workspace=workspace, email=user.email
            )
        self.api(
            user,
            "post",
            "users/me/workspaces/invitations/",
            {"invitations": [str(invitation.id)]},
        )
        if (
            named_role is not None
            and named_role.base_role == role
            and not named_role.is_system
        ):
            member = WorkspaceMember.objects.get(workspace=workspace, member=user)
            self.api(self.owner, "put", f"workspaces/{workspace.slug}/roles/members/{member.id}/",
                     {"role_id": str(named_role.id)})  # fmt: skip
        self.track("Invitation", True)

    # -------------------------------------------------------------------------------------------------- project
    def seed_project(self, workspace, spec):
        slug = workspace.slug
        u = self.users
        lead = u[spec["lead"]]
        project = Project.objects.filter(
            workspace=workspace, identifier=spec["identifier"]
        ).first()
        if project is None:
            self.api(
                self.owner,
                "post",
                f"workspaces/{slug}/projects/",
                {
                    "name": spec["name"],
                    "identifier": spec["identifier"],
                    "description": spec["description"],
                    "network": 2,
                    "project_lead": str(lead.id),
                    **spec["features"],
                },
            )
            project = Project.objects.get(
                workspace=workspace, identifier=spec["identifier"]
            )
            self.track("Project", True)
        else:
            self.track("Project", False)
        base = f"workspaces/{slug}/projects/{project.id}"

        # people
        current = set(
            ProjectMember.objects.filter(project=project, is_active=True).values_list(
                "member_id", flat=True
            )
        )
        missing = [
            {"member_id": str(u[k].id), "role": role}
            for k, role in spec["members"]
            if u[k].id not in current
        ]
        if missing:
            self.api(self.owner, "post", f"{base}/members/", {"members": missing})
        for person_key, _role in spec["members"]:
            self.track("ProjectMember", u[person_key].id not in current)

        # workflow and labels
        existing_states = set(
            State.objects.filter(project=project).values_list("name", flat=True)
        )
        for name, colour, group in spec["extra_states"]:
            if name not in existing_states:
                self.api(
                    self.owner,
                    "post",
                    f"{base}/states/",
                    {"name": name, "color": colour, "group": group},
                )
            self.track("State", name not in existing_states)
        states = {state.name: state for state in State.objects.filter(project=project)}
        existing_labels = set(
            Label.objects.filter(project=project).values_list("name", flat=True)
        )
        for name in spec["labels"]:
            if name not in existing_labels:
                self.api(
                    lead,
                    "post",
                    f"{base}/issue-labels/",
                    {"name": name, "color": data.LABEL_COLOURS[name]},
                )
            self.track("Label", name not in existing_labels)
        labels = {label.name: label for label in Label.objects.filter(project=project)}

        self.seed_teamspaces(workspace, project, base, spec)
        points = self.estimate_points(project, base, lead)
        modules = self.seed_modules(project, base, spec, lead)
        sprint_owner = u[
            spec.get("sprint_owner") or self.scrum_master(spec) or spec["lead"]
        ]
        sprints = self.seed_sprints(project, base, spec, sprint_owner)
        issues, created = self.seed_items(
            project, base, spec, states, labels, points, modules, sprints
        )
        self.finish_sprints(project, base, spec, sprints, sprint_owner, issues, created)
        self.seed_relations(base, spec, issues, lead)
        self.seed_comments_and_links(base, spec, issues, lead)
        self.seed_releases(project, base, spec, issues)
        self.seed_pages(project, base, spec)

    def scrum_master(self, spec):
        """The project's Scrum master (an admin member holding that role), who runs its sprints."""
        for person_key, role in spec["members"]:
            user = self.users[person_key]
            if (
                role == 20
                and WorkspaceMember.objects.filter(
                    member=user, custom_role__key="scrum_master"
                ).exists()
            ):
                return person_key
        return None

    def seed_teamspaces(self, workspace, project, base, spec):
        leads = spec["teamspace_leads"]
        if not leads:
            return
        teams = {
            team.name.lower(): team
            for team in GlobalTeam.objects.filter(workspace=workspace)
        }
        wanted = [str(teams[name.lower()].id) for name in leads]
        enabled = set(
            str(value)
            for value in ProjectTeam.objects.filter(project=project).values_list(
                "global_team_id", flat=True
            )
        )
        if set(wanted) - enabled:
            self.api(
                self.owner, "post", f"{base}/teams/enable/", {"global_team_ids": wanted}
            )
        for name, lead_key in leads.items():
            team = ProjectTeam.objects.get(
                project=project, global_team=teams[name.lower()]
            )
            if team.lead_id is None:
                self.api(
                    self.owner,
                    "patch",
                    f"{base}/teams/{team.id}/",
                    {"lead_id": str(self.users[lead_key].id)},
                )
            self.track("Teamspace", team.lead_id is None)

    def estimate_points(self, project, base, actor):
        """The workspace estimate scale's levels (1-6) as this project's estimate points."""
        project.refresh_from_db()
        if project.estimate_id is None:
            self.api(actor, "get", f"{base}/project-estimates/")
            project.refresh_from_db()
        if project.estimate_id is None:
            return {}
        return {
            point.key: point
            for point in EstimatePoint.objects.filter(estimate_id=project.estimate_id)
        }

    def seed_modules(self, project, base, spec, lead):
        modules = {}
        for name, status, lead_key, start, target, description in spec["modules"]:
            module = Module.objects.filter(project=project, name=name).first()
            if module is None:
                self.api(
                    lead,
                    "post",
                    f"{base}/modules/",
                    {
                        "name": name,
                        "description": description,
                        "status": status,
                        "lead_id": str(self.users[lead_key].id),
                        "start_date": self.iso(start),
                        "target_date": self.iso(target),
                    },
                )
                module = Module.objects.get(project=project, name=name)
                self.track("Module", True)
            else:
                self.track("Module", False)
            modules[name] = module
        return modules

    def date_sprint(self, cycle, start, end):
        """Give a sprint past dates, stored in UTC from the project's day boundaries exactly as the API does."""
        Cycle.objects.filter(pk=cycle.pk).update(
            start_date=convert_to_utc(
                date=self.iso(start), project_id=cycle.project_id, is_start_date=True
            ),
            end_date=convert_to_utc(date=self.iso(end), project_id=cycle.project_id),
        )
        cycle.refresh_from_db()

    def seed_sprints(self, project, base, spec, owner):
        sprints = {}
        for key, name, start, end, description in spec["sprints"]:
            cycle = Cycle.objects.filter(project=project, name=name).first()
            if cycle is None:
                payload = {"name": name, "description": description}
                # A finished sprint is planned first and dated once its work is in, as a team does it;
                # the API doesn't add work to a sprint that has already ended.
                self.api(owner, "post", f"{base}/cycles/", payload)
                cycle = Cycle.objects.get(project=project, name=name)
                if self.day(end) >= self.today:
                    # the running sprint started days ago: history the API won't write (no sprint is planned
                    # in the past), so its dates are set as the API would have stored them
                    self.date_sprint(cycle, start, end)
                self.track("Sprint", True)
            else:
                self.track("Sprint", False)
            sprints[key] = cycle
        return sprints

    def seed_items(self, project, base, spec, states, labels, points, modules, sprints):
        issues, created = {}, set()
        lead = self.users[spec["lead"]]
        moves = []
        for entry in spec["items"]:
            issue = Issue.objects.filter(
                project=project, external_source=data.SOURCE, external_id=entry["key"]
            ).first()
            if issue is None:
                state = states[entry["state"]]
                creator = self.users[entry["by"]] if entry["by"] else lead
                moved = state.group in MOVED_GROUPS and (
                    entry["assignees"] or entry["mover"]
                )
                start_state = states["Todo"] if moved else state
                payload = {
                    "name": entry["title"],
                    "description_html": f"<p>{entry['desc']}</p>"
                    if entry["desc"]
                    else "<p></p>",
                    "state_id": str(start_state.id),
                    "priority": entry["priority"],
                    "assignee_ids": [str(self.users[k].id) for k in entry["assignees"]],
                    "label_ids": [str(labels[name].id) for name in entry["labels"]],
                    "start_date": self.iso(entry["start"]),
                    "target_date": self.iso(entry["due"]),
                    "external_source": data.SOURCE,
                    "external_id": entry["key"],
                }
                point = points.get(entry["level"]) if entry["level"] else None
                # only project admins and leads estimate: work filed by anyone else is sized by the lead afterwards
                creator_estimates = creator == lead or any(
                    self.users[k] == creator and role == 20
                    for k, role in spec["members"]
                )
                if point and creator_estimates:
                    payload["estimate_point"] = str(point.id)
                if entry["parent"]:
                    payload["parent_id"] = str(issues[entry["parent"]].id)
                result = self.api(creator, "post", f"{base}/issues/", payload)
                issue = Issue.objects.get(pk=result["id"])
                if point and not creator_estimates:
                    self.api(
                        lead,
                        "patch",
                        f"{base}/issues/{issue.id}/",
                        {"estimate_point": str(point.id)},
                    )
                created.add(entry["key"])
                if moved:
                    if entry["mover"]:
                        mover = self.users[entry["mover"]]
                    elif state.group == StateGroup.CANCELLED.value:
                        mover = lead
                    else:
                        mover = self.users[entry["assignees"][0]]
                    moves.append((mover, issue, state))
            self.track("WorkItem", entry["key"] in created)
            issues[entry["key"]] = issue

        # sprint and module scope, added for new work only (moving existing work is left to people)
        for key, cycle in sprints.items():
            new_ids = [
                str(issues[e["key"]].id)
                for e in spec["items"]
                if e["sprint"] == key and e["key"] in created
            ]
            if new_ids:
                self.api(
                    self.users[spec["lead"]],
                    "post",
                    f"{base}/cycles/{cycle.id}/cycle-issues/",
                    {"issues": new_ids},
                )
        for name, module in modules.items():
            new_ids = [
                str(issues[e["key"]].id)
                for e in spec["items"]
                if e["module"] == name and e["key"] in created
            ]
            if new_ids:
                self.api(
                    lead,
                    "post",
                    f"{base}/modules/{module.id}/issues/",
                    {"issues": new_ids},
                )

        # the person doing the work moves it, as on the board
        for mover, issue, state in moves:
            self.api(
                mover,
                "patch",
                f"{base}/issues/{issue.id}/",
                {"state_id": str(state.id)},
            )
        return issues, created

    def finish_sprints(self, project, base, spec, sprints, owner, issues, created):
        for key, _name, start, end, _description in spec["sprints"]:
            cycle = sprints[key]
            if cycle.start_date is None and self.day(end) < self.today:
                # dated after the fact: the API refuses dates in the past, so they're set as it would store them
                self.date_sprint(cycle, start, end)
        # Work made just now gets the dates it would have had: planned before its sprint, finished inside it.
        # Only timestamps the API sets itself (created_at, completed_at) are adjusted, and only for new work.
        windows = {key: (start, end) for key, _n, start, end, _d in spec["sprints"]}
        today_offset = (self.today - self.anchor).days
        for entry in spec["items"]:
            if entry["key"] not in created:
                continue
            issue = Issue.objects.select_related("state").get(
                pk=issues[entry["key"]].pk
            )
            window = windows.get(entry["sprint"])
            planned = (
                window[0] - 3
                if window
                else (entry["start"] if entry["start"] is not None else -10) - 2
            )
            planned = min(planned, today_offset - 1)
            changes = {"created_at": self.moment(planned)}
            if issue.state.group in FINISHED_GROUPS:
                finished = (
                    entry["due"] if entry["due"] is not None else today_offset - 1
                )
                if window:
                    finished = min(finished, window[1])
                finished = max(min(finished, today_offset - 1), planned)
                changes["completed_at"] = self.moment(finished, end_of_day=True)
            Issue.objects.filter(pk=issue.pk).update(**changes)

    def seed_relations(self, base, spec, issues, lead):
        for issue_key, relation, related_key in spec["relations"]:
            issue, related = issues[issue_key], issues[related_key]
            exists = IssueRelation.objects.filter(
                issue=issue, related_issue=related
            ).exists() or (
                IssueRelation.objects.filter(
                    issue=related, related_issue=issue
                ).exists()
            )
            if not exists:
                self.api(
                    lead,
                    "post",
                    f"{base}/issues/{issue.id}/issue-relation/",
                    {"relation_type": relation, "issues": [str(related.id)]},
                )
            self.track("Relation", not exists)

    def seed_comments_and_links(self, base, spec, issues, lead):
        for issue_key, author_key, text in spec["comments"]:
            issue, author, html = (
                issues[issue_key],
                self.users[author_key],
                f"<p>{text}</p>",
            )
            exists = IssueComment.objects.filter(
                issue=issue, actor=author, comment_html=html
            ).exists()
            if not exists:
                self.api(
                    author,
                    "post",
                    f"{base}/issues/{issue.id}/comments/",
                    {"comment_html": html},
                )
            self.track("Comment", not exists)
        for issue_key, title, url in spec["links"]:
            issue = issues[issue_key]
            exists = IssueLink.objects.filter(issue=issue, url=url).exists()
            if not exists:
                self.api(
                    lead,
                    "post",
                    f"{base}/issues/{issue.id}/issue-links/",
                    {"title": title, "url": url},
                )
            self.track("Link", not exists)

    def seed_releases(self, project, base, spec, issues):
        for (
            name,
            status,
            tag,
            target,
            released,
            lead_key,
            description,
            issue_keys,
        ) in spec["releases"]:
            lead = self.users[lead_key]
            release = ProjectRelease.objects.filter(project=project, name=name).first()
            self.track("Release", release is None)
            if release is None:
                self.api(
                    lead,
                    "post",
                    f"{base}/releases/",
                    {
                        "name": name,
                        "status": status,
                        "tag": tag,
                        "target_date": self.iso(target),
                        "actual_date": self.iso(released),
                        "lead_id": str(lead.id),
                        "description_html": f"<p>{description}</p>",
                    },
                )
                release = ProjectRelease.objects.get(project=project, name=name)
            linked = set(
                ProjectReleaseIssue.objects.filter(release=release).values_list(
                    "issue_id", flat=True
                )
            )
            new_ids = [
                str(issues[k].id) for k in issue_keys if issues[k].id not in linked
            ]
            if new_ids:
                self.api(
                    lead,
                    "post",
                    f"{base}/releases/{release.id}/issues/",
                    {"issue_ids": new_ids},
                )

    def seed_pages(self, project, base, spec):
        for name, owner_key, html in spec["pages"]:
            exists = Page.objects.filter(
                project_pages__project=project, name=name
            ).exists()
            if not exists:
                self.api(
                    self.users[owner_key],
                    "post",
                    f"{base}/pages/",
                    {"name": name, "description_html": html, "access": 0},
                )
            self.track("Page", not exists)
