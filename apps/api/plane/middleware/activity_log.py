# Python imports
import logging

# Module imports
from plane.utils import activity_log as log
from plane.utils.ip_address import get_client_ip

logger = logging.getLogger("plane.activity_log")

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class ActivityLogMiddleware:
    """
    Records every successful change made through a workspace's API (web app or API token) in the workspace's
    activity log: who did what to which thing, in which project, and the fields they sent. Logging never breaks
    the request: any failure here is swallowed and logged.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self._workspace_ids = {}

    def __call__(self, request):
        if request.method not in WRITE_METHODS:
            return self.get_response(request)
        try:
            parsed = log.parse_path(request.path)
        except Exception:
            parsed = None
        if parsed is None:
            return self.get_response(request)

        # what has to be read before the view runs: the body, and the names of things that may be deleted
        body = None
        before = {}
        try:
            body = log.read_json_body(request)
            info = parsed[2]
            if info["resource_id"] and request.method in ("DELETE", "PATCH", "PUT"):
                before["resource_name"] = log.name_of(info["resource_type"], info["resource_id"])
            if info["resource_id"] and request.method in ("PATCH", "PUT") and not info["verb"]:
                # what the changed fields were, to show "from → to"
                before["fields"] = log.snapshot_before(info["resource_type"], info["resource_id"], body, slug=parsed[0])
            if info["parent_id"]:
                before["parent_name"] = log.name_of(info["parent_type"], info["parent_id"])
            if info["project_id"]:
                before["project_name"] = log.name_of("project", info["project_id"])
        except Exception:
            logger.exception("Activity log: could not read the request")

        response = self.get_response(request)

        try:
            if 200 <= response.status_code < 400:
                self.record(request, response, parsed, body, before)
        except Exception:
            logger.exception("Activity log: could not record %s %s", request.method, request.path)
        return response

    def workspace_id(self, slug):
        if slug not in self._workspace_ids:
            from plane.db.models import Workspace

            workspace_id = Workspace.objects.filter(slug=slug).values_list("id", flat=True).first()
            if workspace_id is None:
                return None
            self._workspace_ids[slug] = workspace_id
        return self._workspace_ids[slug]

    def record(self, request, response, parsed, body, before):
        from plane.db.models import WorkspaceActivityLog

        slug, via_token, info = parsed
        user = getattr(request, "user", None)
        if not (user is not None and getattr(user, "is_authenticated", False)):
            return
        workspace_id = self.workspace_id(slug)
        if workspace_id is None:
            return

        resource_id = info["resource_id"]
        resource_name = before.get("resource_name", "")
        if request.method == "POST" and not resource_id:
            created_id, created_name = log.name_from_response(getattr(response, "data", None))
            resource_id = created_id
            # the stored name is the richest (e.g. "MOB-12 Build the login" for a work item)
            resource_name = (log.name_of(info["resource_type"], created_id) if created_id else "") or created_name
            resource_name = resource_name or before.get("resource_name", "")
        if not resource_name and resource_id:
            resource_name = log.name_of(info["resource_type"], resource_id)
        if not resource_name and isinstance(body, dict):
            resource_name = str(body.get("name") or body.get("title") or body.get("email") or "")[:300]
        if info["resource_type"] == "workspace":
            resource_name = resource_name or slug

        parent_type, parent_id, parent_name = info["parent_type"], info["parent_id"], before.get("parent_name", "")
        if parent_type == "project":
            parent_type, parent_id, parent_name = "", "", ""

        WorkspaceActivityLog.objects.create(
            workspace_id=workspace_id,
            actor=user,
            action=log.action_for(request.method, info["verb"]),
            resource_type=info["resource_type"][:64],
            resource_id=str(resource_id)[:64],
            resource_name=resource_name[:500],
            parent_type=parent_type[:64],
            parent_id=parent_id[:64],
            parent_name=parent_name[:500],
            verb=info["verb"][:64],
            project_id=info["project_id"],
            project_name=before.get("project_name", "")[:255],
            changes=log.changes_from_body(body, before.get("fields")),
            method=request.method,
            path=request.path[:500],
            status_code=response.status_code,
            via_api_token=via_token,
            ip_address=(get_client_ip(request) or "")[:64],
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
