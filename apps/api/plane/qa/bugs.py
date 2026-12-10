"""
Raising a bug from QA: a normal work item of the project, plus its QA details (QaBug).
From a failed case the bug is filled in from the case; a defect found outside the test cases has no case.
"""

from django.db import transaction

from django.utils import timezone

from plane.db.models import QaBug, QaBugStatusChange, QaDefectStatus, QaEvidence, QaTestRun

from .config import default_status, ensure_defect_statuses, result_scheme
from .results import FAILED, PASSED

PRIORITIES = ["urgent", "high", "medium", "low", "none"]

FIELD_LABELS = {
    "steps": "Steps to reproduce",
    "expected": "Expected result",
    "actual": "Actual result",
    "evidence": "Evidence",
    "found_in_build": "Found in build",
    "environment": "Environment",
    "assignee": "Assignee",
    "labels": "Labels",
    "priority": "Priority",
}


def missing_fields(settings, data, evidence_count, evidence_severities=()):
    """
    The required fields (from the QA settings) this bug leaves empty, as {field: message}. evidence_severities: the
    severity keys that need evidence when the evidence rule goes by severity.
    """
    filled = {
        "steps": bool(data.get("steps", "").strip()),
        "expected": bool(data.get("expected_result", "").strip()),
        "actual": bool(data.get("actual_result", "").strip()),
        "evidence": evidence_count > 0,
        "found_in_build": bool(data.get("found_in_build", "").strip()),
        "environment": bool(data.get("environment", "").strip()),
        "assignee": bool(data.get("assignee_ids")),
        "labels": bool(data.get("labels")),
        "priority": data.get("priority") not in (None, "", "none"),
    }
    required = set(settings.required_bug_fields or []) | {"priority"}
    # evidence can also be required by severity
    rule = settings.evidence_required
    severity = data.get("severity", "")
    if rule == settings.EvidenceRequired.EVERY or (
        rule == settings.EvidenceRequired.CRITICAL_MAJOR and severity in evidence_severities
    ):
        required.add("evidence")
    return {field: f"{FIELD_LABELS[field]} is required." for field in sorted(required) if not filled.get(field)}


@transaction.atomic
def create_bug(
    project, actor, data, *, tracker, module, service, test_result, carry_evidence, source_issue=None, cases=()
):
    """
    Create a QA bug (QA keeps it; it is not a work item), numbered in its project. The failed case's evidence is
    carried into the bug when carry_evidence is on; new Jam links are added too. Raised from a work item
    (Add to defect), it keeps that work item and the test cases it covers. Returns the QaBug.
    """
    carried = list(test_result.evidence.all()) if test_result is not None and carry_evidence else []
    new_urls = [url for url in data.get("evidence_urls", []) if url]
    # the next number of the project, taken under a lock so two bugs never share one
    last = (
        QaBug.all_objects.select_for_update()
        .filter(project=project, tracker=tracker)
        .order_by("-number")
        .values_list("number", flat=True)
        .first()
    )
    bug = QaBug.objects.create(
        project=project,
        tracker=tracker,
        number=(last or 0) + 1,
        title=data["name"].strip(),
        description=data.get("description", "").strip(),
        labels=list(data.get("labels", [])),
        module=module,
        service=service,
        run=test_result.run if test_result is not None else None,
        test_result=test_result,
        source_issue=source_issue,
        severity=data.get("severity", ""),
        priority=data.get("priority", ""),
        found_in_build=data.get("found_in_build", "").strip(),
        environment=data.get("environment", "").strip(),
        caller_name=data.get("caller_name", "").strip(),
        caller_phone=data.get("caller_phone", "").strip(),
        caller_channel=data.get("caller_channel", "").strip(),
        caller_account=data.get("caller_account", "").strip(),
        steps=data.get("steps", "").strip(),
        expected_result=data.get("expected_result", "").strip(),
        actual_result=data.get("actual_result", "").strip(),
        status=default_status(ensure_defect_statuses(tracker)),
        created_by=actor,
    )
    if cases:
        bug.cases.set(cases)
    evidence = (
        [
            QaEvidence(
                project_id=project.id,
                workspace_id=project.workspace_id,
                bug=bug,
                kind=item.kind,
                url=item.url,
                asset_id=item.asset_id,
                caption=item.caption,
                created_by=actor,
            )
            for item in carried
        ]
        + [
            QaEvidence(
                project_id=project.id,
                workspace_id=project.workspace_id,
                bug=bug,
                kind=QaEvidence.Kind.JAM,
                url=url,
                created_by=actor,
            )
            for url in new_urls
        ]
        + [
            QaEvidence(
                project_id=project.id,
                workspace_id=project.workspace_id,
                bug=bug,
                kind=QaEvidence.Kind.IMAGE,
                asset=asset,
                caption=(asset.attributes or {}).get("name", "")[:500],
                created_by=actor,
            )
            for asset in data.get("evidence_assets", [])
        ]
    )
    QaEvidence.objects.bulk_create(evidence)
    if data.get("assignee_ids"):
        bug.assignees.set(data["assignee_ids"])
        notify_assigned(bug, data["assignee_ids"], actor)
    return bug


def notify_assigned(bug, user_ids, actor):
    """Once the defect is saved, tell the people it was just assigned to."""
    from plane.qa.notify import defect_assigned

    ids, actor_id = [str(i) for i in user_ids], getattr(actor, "pk", None)
    transaction.on_commit(lambda: defect_assigned(bug.pk, ids, actor_id))


# a defect status of these kinds records the same result on the defect's case, while its run is open
RETEST_RESULT = {QaDefectStatus.Kind.PASSED: (PASSED, "passed"), QaDefectStatus.Kind.FAILED: (FAILED, "failed")}


@transaction.atomic
def change_status(bug, new_status, actor, note=""):
    """
    Move a defect to another status and keep the change in its history. A passed or failed status (a retest) also
    records Passed or Failed on its case, when the case's run is not closed. Returns True when the case changed.
    """
    old = bug.status
    QaBugStatusChange.objects.create(
        project_id=bug.project_id,
        workspace_id=bug.workspace_id,
        bug=bug,
        from_status=old,
        to_status=new_status,
        from_name=old.name if old else "",
        to_name=new_status.name,
        note=note.strip(),
        created_by=actor,
    )
    bug.status = new_status
    bug.updated_by = actor
    bug.save(update_fields=["status", "updated_by", "updated_at"])

    result = bug.test_result
    retest = RETEST_RESULT.get(new_status.kind)
    if result is None or retest is None or result.run.status == QaTestRun.Status.CLOSED:
        return False
    kind, key = retest
    scheme = result_scheme(bug.tracker)
    if scheme.kind(result.result) == kind or key not in scheme.counts_as:
        return False
    result.result = key
    result.executed_by = actor
    result.executed_at = timezone.now()
    result.updated_by = actor
    result.save(update_fields=["result", "executed_by", "executed_at", "updated_by", "updated_at"])
    return True
