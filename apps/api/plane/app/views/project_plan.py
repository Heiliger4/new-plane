"""
The project plan's API: the plan (phases, deliverables and their numbers), a deliverable's scope, actions and remarks,
the baseline, the weekly status updates, and the workspace portfolio.

Who may do what: project members read the plan; project admins and the plan's manager (PM) change it; a deliverable's
owner sets its manual progress and pending reason and keeps its actions and remarks; an action's assignee ticks it.
"""

# Python imports
from datetime import date

# Django imports
from django.db import IntegrityError, connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    Issue,
    Module,
    PlanAction,
    PlanDeliverable,
    PlanDeliverableScope,
    PlanHealth,
    PlanPhase,
    PlanRemark,
    PlanStatusUpdate,
    Project,
    ProjectMember,
    ProjectRelease,
    WorkspaceMember,
)
from plane.utils.permissions.work_items import is_project_admin
from plane.utils.project_plan import plan as plans
from plane.utils.project_plan.serialize import deliverable_detail, plan_data, update_data, update_list_item

from .base import BaseAPIView

DISABLED = "The plan is not turned on for this project."
EDIT_DENIED = "Only project admins and the plan's manager change the plan."
OWNER_DENIED = "Only the deliverable's owner, project admins and the plan's manager do this."


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _date(value):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ValueError("Use a date like 2026-12-31.") from None


def _member_id(project, value):
    """A project member's id, None for empty; ValueError for anyone else."""
    if value in (None, ""):
        return None
    if not ProjectMember.objects.filter(project=project, member_id=value, is_active=True).exists():
        raise ValueError("Pick a member of this project.")
    return value


class PlanContext:
    """The project, its plan and what the person may do with it."""

    def __init__(self, request, slug, project_id, create=False):
        self.user = request.user
        self.slug = slug
        self.project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
        self.enabled = self.project.plan_view
        self.plan = plans.plan_for(self.project, create=create and self.enabled)
        self._admin = None

    @property
    def can_edit(self):
        if self._admin is None:
            self._admin = is_project_admin(self.user, self.slug, self.project.id) or (
                self.plan is not None and str(self.plan.manager_id) == str(self.user.id)
            )
        return self._admin

    def can_keep(self, deliverable):
        """Owner-level work on a deliverable: its progress, pending reason, actions and remarks."""
        return self.can_edit or str(deliverable.owner_id) == str(self.user.id)

    def deliverable(self, deliverable_id):
        return get_object_or_404(PlanDeliverable, pk=deliverable_id, plan=self.plan)


def _context(request, slug, project_id, create=False):
    ctx = PlanContext(request, slug, project_id, create=create)
    if not ctx.enabled:
        return None, _error(DISABLED, status.HTTP_403_FORBIDDEN)
    if ctx.plan is None:
        return None, _error("This project has no plan yet.", status.HTTP_404_NOT_FOUND)
    return ctx, None


class ProjectPlanEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        ctx, denied = _context(request, slug, project_id, create=True)
        if denied:
            return denied
        return Response(plan_data(ctx.plan, ctx.can_edit))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id):
        ctx, denied = _context(request, slug, project_id, create=True)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        if "manager_id" in request.data:
            try:
                ctx.plan.manager_id = _member_id(ctx.project, request.data.get("manager_id"))
            except ValueError as error:
                return _error(str(error))
            ctx.plan.save(update_fields=["manager", "updated_at"])
        return Response(plan_data(ctx.plan, ctx.can_edit))


class ProjectPlanBaselineEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        plans.set_baseline(ctx.plan, request.user)
        plans.refresh_soon()
        return Response(plan_data(ctx.plan, ctx.can_edit))


class PlanPhaseEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        name = str(request.data.get("name", "")).strip()[:255]
        if not name:
            return _error("Name the phase.")
        last = ctx.plan.phases.order_by("-sort_order").values_list("sort_order", flat=True).first() or 0
        phase = PlanPhase.objects.create(plan=ctx.plan, name=name, sort_order=last + 1000, project=ctx.project)
        return Response(
            {"id": str(phase.id), "name": phase.name, "sort_order": phase.sort_order}, status=status.HTTP_201_CREATED
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, phase_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        phase = get_object_or_404(PlanPhase, pk=phase_id, plan=ctx.plan)
        if "name" in request.data:
            name = str(request.data.get("name", "")).strip()[:255]
            if not name:
                return _error("Name the phase.")
            phase.name = name
        if "sort_order" in request.data:
            phase.sort_order = float(request.data["sort_order"])
        phase.save()
        plans.refresh_soon()
        return Response({"id": str(phase.id), "name": phase.name, "sort_order": phase.sort_order})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, phase_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        phase = get_object_or_404(PlanPhase, pk=phase_id, plan=ctx.plan)
        if PlanDeliverable.objects.filter(phase=phase).exists():
            return _error("Move or delete this phase's deliverables first.")
        phase.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _apply_deliverable(ctx, deliverable, data, full):
    """Set the fields `data` gives; `full` (admins and the PM) may change everything, the owner only their part."""
    owner_fields = {"manual_progress", "pending_reason", "description"}
    fields = set(data) & {"name", "phase_id", "owner_id", "start_date", "due_date", "sort_order", *owner_fields}
    if not full and fields - owner_fields:
        raise PermissionError(EDIT_DENIED)
    if "name" in fields:
        name = str(data.get("name", "")).strip()[:255]
        if not name:
            raise ValueError("Name the deliverable.")
        deliverable.name = name
    if "phase_id" in fields:
        deliverable.phase = get_object_or_404(PlanPhase, pk=data["phase_id"], plan=ctx.plan)
    if "owner_id" in fields:
        deliverable.owner_id = _member_id(ctx.project, data.get("owner_id"))
    if "start_date" in fields:
        deliverable.start_date = _date(data.get("start_date"))
    if "due_date" in fields:
        deliverable.due_date = _date(data.get("due_date"))
    if deliverable.start_date and deliverable.due_date and deliverable.start_date > deliverable.due_date:
        raise ValueError("The start date is after the due date.")
    if "sort_order" in fields:
        deliverable.sort_order = float(data["sort_order"])
    if "description" in fields:
        deliverable.description = str(data.get("description") or "")[:5000]
    if "pending_reason" in fields:
        deliverable.pending_reason = str(data.get("pending_reason") or "").strip()[:500]
    if "manual_progress" in fields:
        value = data.get("manual_progress")
        if value in (None, ""):
            deliverable.manual_progress = None
        else:
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise ValueError("Progress is a number from 0 to 100.") from None
            if not 0 <= value <= 100:
                raise ValueError("Progress is a number from 0 to 100.")
            deliverable.manual_progress = value


class PlanDeliverableEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        return Response(
            deliverable_detail(deliverable, {"can_edit": ctx.can_edit, "can_keep": ctx.can_keep(deliverable)})
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        ctx, denied = _context(request, slug, project_id, create=True)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        if not request.data.get("phase_id"):
            return _error("Pick a phase.")
        deliverable = PlanDeliverable(
            plan=ctx.plan, project=ctx.project, added_after_baseline=ctx.plan.baseline_at is not None
        )
        try:
            _apply_deliverable(ctx, deliverable, {"name": "", **request.data}, full=True)
        except ValueError as error:
            return _error(str(error))
        last = (
            PlanDeliverable.objects.filter(phase=deliverable.phase)
            .order_by("-sort_order")
            .values_list("sort_order", flat=True)
            .first()
            or 0
        )
        if "sort_order" not in request.data:
            deliverable.sort_order = last + 1000
        deliverable.save()
        plans.refresh_soon()
        return Response(
            deliverable_detail(deliverable, {"can_edit": True, "can_keep": True}), status=status.HTTP_201_CREATED
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        if not ctx.can_keep(deliverable):
            return _error(OWNER_DENIED, status.HTTP_403_FORBIDDEN)
        try:
            _apply_deliverable(ctx, deliverable, request.data, full=ctx.can_edit)
        except PermissionError as error:
            return _error(str(error), status.HTTP_403_FORBIDDEN)
        except ValueError as error:
            return _error(str(error))
        deliverable.save()
        plans.refresh_soon()
        return Response(
            deliverable_detail(deliverable, {"can_edit": ctx.can_edit, "can_keep": ctx.can_keep(deliverable)})
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        ctx.deliverable(deliverable_id).delete()
        plans.refresh_soon()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanDeliverableScopeEndpoint(BaseAPIView):
    """Add modules, work items or releases to a deliverable's scope (each from this project), or take one out."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        deliverable = ctx.deliverable(deliverable_id)
        targets = {
            "module": Module.objects.filter(project=ctx.project, pk__in=request.data.get("module_ids") or []),
            "issue": Issue.issue_objects.filter(project=ctx.project, pk__in=request.data.get("issue_ids") or []),
            "release": ProjectRelease.objects.filter(project=ctx.project, pk__in=request.data.get("release_ids") or []),
        }
        asked = sum(len(request.data.get(f"{kind}_ids") or []) for kind in targets)
        found = {kind: list(queryset.values_list("id", flat=True)) for kind, queryset in targets.items()}
        if not asked:
            return _error("Pick modules, work items or a release.")
        if sum(len(ids) for ids in found.values()) != asked:
            return _error("Only this project's modules, work items and releases can be added.")
        with transaction.atomic():
            for kind, ids in found.items():
                existing = set(
                    PlanDeliverableScope.objects.filter(deliverable=deliverable, **{f"{kind}_id__in": ids}).values_list(
                        f"{kind}_id", flat=True
                    )
                )
                PlanDeliverableScope.objects.bulk_create(
                    [
                        PlanDeliverableScope(
                            deliverable=deliverable,
                            project=ctx.project,
                            workspace_id=ctx.project.workspace_id,
                            **{f"{kind}_id": target},
                        )
                        for target in ids
                        if target not in existing
                    ]
                )
        plans.refresh_soon()
        return Response(
            deliverable_detail(deliverable, {"can_edit": True, "can_keep": True}), status=status.HTTP_201_CREATED
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, deliverable_id, scope_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        deliverable = ctx.deliverable(deliverable_id)
        PlanDeliverableScope.objects.filter(deliverable=deliverable, pk=scope_id).delete(soft=False)
        plans.refresh_soon()
        return Response(deliverable_detail(deliverable, {"can_edit": True, "can_keep": True}))


class PlanActionEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        if not ctx.can_keep(deliverable):
            return _error(OWNER_DENIED, status.HTTP_403_FORBIDDEN)
        title = str(request.data.get("title", "")).strip()[:500]
        if not title:
            return _error("Write the action.")
        try:
            action = PlanAction.objects.create(
                deliverable=deliverable,
                project=ctx.project,
                title=title,
                assignee_id=_member_id(ctx.project, request.data.get("assignee_id")),
                due_date=_date(request.data.get("due_date")),
                sort_order=(deliverable.actions.count() + 1) * 1000,
            )
        except ValueError as error:
            return _error(str(error))
        return Response({"id": str(action.id)}, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, deliverable_id, action_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        action = get_object_or_404(PlanAction, pk=action_id, deliverable=deliverable)
        keeps = ctx.can_keep(deliverable)
        # the assignee may tick their own action; the rest is the owner's
        if not keeps and not (str(action.assignee_id) == str(request.user.id) and set(request.data) <= {"done"}):
            return _error(OWNER_DENIED, status.HTTP_403_FORBIDDEN)
        try:
            if "title" in request.data:
                title = str(request.data.get("title", "")).strip()[:500]
                if not title:
                    return _error("Write the action.")
                action.title = title
            if "assignee_id" in request.data:
                action.assignee_id = _member_id(ctx.project, request.data.get("assignee_id"))
            if "due_date" in request.data:
                action.due_date = _date(request.data.get("due_date"))
        except ValueError as error:
            return _error(str(error))
        if "done" in request.data:
            action.done_at = timezone.now() if request.data.get("done") else None
        action.save()
        return Response({"id": str(action.id), "done_at": action.done_at})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, deliverable_id, action_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        if not ctx.can_keep(deliverable):
            return _error(OWNER_DENIED, status.HTTP_403_FORBIDDEN)
        PlanAction.objects.filter(pk=action_id, deliverable=deliverable).delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanRemarkEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, deliverable_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        if not ctx.can_keep(deliverable):
            return _error(OWNER_DENIED, status.HTTP_403_FORBIDDEN)
        text = str(request.data.get("text", "")).strip()[:5000]
        if not text:
            return _error("Write the update.")
        remark = PlanRemark.objects.create(deliverable=deliverable, project=ctx.project, text=text)
        plans.refresh_soon()
        return Response({"id": str(remark.id)}, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, deliverable_id, remark_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        deliverable = ctx.deliverable(deliverable_id)
        remark = get_object_or_404(PlanRemark, pk=remark_id, deliverable=deliverable)
        if not ctx.can_edit and str(remark.created_by_id) != str(request.user.id):
            return _error(
                "Only its author, project admins and the plan's manager delete an update.", status.HTTP_403_FORBIDDEN
            )
        remark.delete(soft=False)
        plans.refresh_soon()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanStatusUpdateEndpoint(BaseAPIView):
    """The weekly updates: the list, this week's (drafted on demand), one, a draft's health and risks, publishing."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, update_id=None):
        ctx, denied = _context(request, slug, project_id, create=True)
        if denied:
            return denied
        if update_id == "current" or update_id is None and request.query_params.get("current"):
            return Response(update_data(plans.draft_for_week(ctx.plan), ctx.can_edit))
        if update_id:
            update = get_object_or_404(PlanStatusUpdate, pk=update_id, plan=ctx.plan)
            return Response(update_data(update, ctx.can_edit))
        updates = PlanStatusUpdate.objects.filter(plan=ctx.plan).order_by("-week_start")[:60]
        return Response([update_list_item(update) for update in updates])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, update_id):
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        update = get_object_or_404(PlanStatusUpdate, pk=update_id, plan=ctx.plan)
        if update.status != PlanStatusUpdate.Status.DRAFT:
            return _error("A published update doesn't change.")
        if "health" in request.data:
            health = request.data.get("health") or ""
            if health and health not in PlanHealth.values:
                return _error("Pick on track, at risk or off track.")
            update.health = health
        if "risks" in request.data:
            update.risks = str(request.data.get("risks") or "")[:10000]
        update.save()
        return Response(update_data(update, ctx.can_edit))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, update_id):
        """Publish a draft."""
        ctx, denied = _context(request, slug, project_id)
        if denied:
            return denied
        if not ctx.can_edit:
            return _error(EDIT_DENIED, status.HTTP_403_FORBIDDEN)
        update = get_object_or_404(PlanStatusUpdate, pk=update_id, plan=ctx.plan)
        if update.status != PlanStatusUpdate.Status.DRAFT:
            return _error("This update is already published.")
        if "health" in request.data:
            health = request.data.get("health") or ""
            if health not in PlanHealth.values:
                return _error("Pick on track, at risk or off track.")
            update.health = health
        if "risks" in request.data:
            update.risks = str(request.data.get("risks") or "")[:10000]
        try:
            plans.publish(update, request.user)
        except IntegrityError:
            return _error("This week's update was just published.")
        return Response(update_data(update, ctx.can_edit))


class IssuePlanDeliverablesEndpoint(BaseAPIView):
    """The deliverables a work item counts toward (from their modules, releases or picked by hand)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        project = get_object_or_404(Project, pk=project_id, workspace__slug=slug)
        if not project.plan_view:
            return Response([])
        sql = """
        SELECT DISTINCT d.id, d.name FROM plan_deliverable_scopes s
        JOIN plan_deliverables d ON d.id = s.deliverable_id AND d.deleted_at IS NULL
        LEFT JOIN module_issues mi ON mi.module_id = s.module_id AND mi.deleted_at IS NULL
        LEFT JOIN project_release_issues ri ON ri.release_id = s.release_id AND ri.deleted_at IS NULL
        WHERE s.deleted_at IS NULL AND d.project_id = %s
          AND (s.issue_id = %s OR mi.issue_id = %s OR ri.issue_id = %s)
        ORDER BY d.name
        """
        with connection.cursor() as cursor:
            cursor.execute(sql, [str(project_id)] + [str(issue_id)] * 3)
            rows = cursor.fetchall()
        return Response([{"id": str(row[0]), "name": row[1]} for row in rows])


class PlanPortfolioEndpoint(BaseAPIView):
    """
    Every project with a plan: its health (the latest published update, else the suggestion), progress, overdue
    deliverables and last update, read from the stored plan status. Workspace admins see every project, others the
    projects they are in.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        member = WorkspaceMember.objects.filter(workspace__slug=slug, member=request.user, is_active=True).first()
        projects = Project.objects.filter(workspace__slug=slug, plan_view=True, archived_at__isnull=True)
        if member is None or member.role != ROLE.ADMIN.value:
            projects = projects.filter(
                project_projectmember__member=request.user, project_projectmember__is_active=True
            )
        projects = {str(p.id): p for p in projects.distinct()}
        if not projects:
            return Response([])
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT project_id, progress, status, overdue_days, slip_days FROM {plans.MATERIALIZED_VIEW} "
                "WHERE project_id = ANY(%s::uuid[])",
                [list(projects)],
            )
            rows = cursor.fetchall()
        stats = {}
        for project_id, progress, state, overdue, slip in rows:
            entry = stats.setdefault(str(project_id), {"rows": []})
            entry["rows"].append(
                {
                    "progress": progress,
                    "status": state,
                    "overdue_days": overdue,
                    "slip_days": slip,
                    "added_after_baseline": False,
                }
            )
        latest = {}
        for update in (
            PlanStatusUpdate.objects.filter(project_id__in=list(projects), status=PlanStatusUpdate.Status.PUBLISHED)
            .order_by("project_id", "-week_start")
            .distinct("project_id")
        ):
            latest[str(update.project_id)] = update
        from plane.db.models import ProjectPlan

        managers = dict(
            ProjectPlan.objects.filter(project_id__in=list(projects)).values_list("project_id", "manager_id")
        )
        result = []
        for project_id, project in projects.items():
            rows_for = stats.get(project_id, {"rows": []})["rows"]
            summary = plans.summarize(rows_for)
            update = latest.get(project_id)
            result.append(
                {
                    "project_id": project_id,
                    "name": project.name,
                    "identifier": project.identifier,
                    "manager_id": str(managers.get(project.id)) if managers.get(project.id) else None,
                    "health": (update.health if update else "") or summary["suggested_health"],
                    "health_set": bool(update and update.health),
                    "progress": summary["progress"],
                    "deliverables": summary["deliverables"],
                    "overdue": summary["overdue"],
                    "last_update": update.week_start if update else None,
                    "last_update_id": str(update.id) if update else None,
                    "stale": bool(update is None or (plans.week_start() - update.week_start).days > 7),
                    "risks": update.risks if update else "",
                }
            )
        result.sort(key=lambda item: ({"off_track": 0, "at_risk": 1}.get(item["health"], 2), item["name"].lower()))
        return Response(result)
