"""
A project on hold is frozen: nothing inside it changes (work items, comments, cycles, modules, pages, labels, states,
members...) until a project admin makes it active again in its settings. Checked once for every request (the base
views call `refuse_if_frozen`), so no endpoint can forget it. Reading is unaffected, and so are each person's own
settings: their layout and filters, favourites and following a work item.
"""

# Python imports
import re

# Third party imports
from rest_framework.exceptions import APIException

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
FROZEN_MESSAGE = "This project is on hold: nothing in it can be changed until a project admin makes it active again."

# a person's own settings, which stay theirs to change in a project on hold
PERSONAL = re.compile(
    r"/(user-properties|user-favorite-[a-z]+|favorite-pages|preferences/member|subscribe|issue-subscribers)(/|$)"
)


class ProjectOnHold(APIException):
    status_code = 423
    default_code = "project_on_hold"

    def __init__(self):
        super().__init__(detail={"error": FROZEN_MESSAGE, "code": "project_on_hold"})


def _project_id(kwargs):
    project_id = kwargs.get("project_id")
    if project_id:
        return project_id
    anchor = kwargs.get("anchor")
    if anchor:
        # a published project's public board (comments and reactions from visitors)
        from plane.db.models import DeployBoard

        return DeployBoard.objects.filter(anchor=anchor).values_list("project_id", flat=True).first()
    return None


def refuse_if_frozen(request, kwargs):
    """Raise ProjectOnHold for a change inside a project that's on hold."""
    if request.method in SAFE_METHODS or PERSONAL.search(request.path):
        return
    project_id = _project_id(kwargs)
    if not project_id:
        return
    from plane.db.models import Project

    if Project.objects.filter(pk=project_id, status="on_hold").exists():
        raise ProjectOnHold()
