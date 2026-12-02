"""reset_kpi_scores: clears the calculated KPI scores (both leaderboards), only with --yes, per workspace if asked."""

from datetime import date
from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import call_command

from plane.db.models import (
    DeveloperPointLedger,
    KPICalculationRun,
    KPIDefinition,
    KPIEvaluation,
    KPIScoreSnapshot,
    User,
    Workspace,
)


def scored_workspace(owner, name):
    workspace = Workspace.objects.create(name=name, owner=owner, slug=f"{name}-{uuid4().hex[:6]}")
    run = KPICalculationRun.objects.create(
        workspace=workspace,
        trigger="manual",
        status="completed",
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 31),
    )
    KPIScoreSnapshot.objects.create(
        workspace=workspace,
        run=run,
        member=owner,
        template_key="dev",
        version="1",
        period_start=date(2026, 12, 1),
        overall_score=87,
    )
    kpi = KPIDefinition.objects.create(workspace=workspace, name="Tasks", code="tasks", metric_type="TASK_COUNT")
    KPIEvaluation.objects.create(
        workspace=workspace,
        developer=owner,
        kpi=kpi,
        metric_type="TASK_COUNT",
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 31),
        score=90,
    )
    DeveloperPointLedger.objects.create(
        workspace=workspace,
        developer=owner,
        trigger_event="TASK_COMPLETED_EARLY",
        points_awarded=10,
        reason="Done",
        dedupe_key=uuid4().hex,
    )
    return workspace


def rows(workspace):
    return [
        model.all_objects.filter(workspace=workspace).count()
        for model in (KPIScoreSnapshot, KPICalculationRun, KPIEvaluation, DeveloperPointLedger)
    ]


@pytest.mark.django_db
def test_counts_only_without_yes_then_clears_one_workspace():
    owner = User.objects.create(email=f"o-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex[:10])
    first, second = scored_workspace(owner, "first"), scored_workspace(owner, "second")

    out = StringIO()
    call_command("reset_kpi_scores", stdout=out)
    assert "would be cleared" in out.getvalue()
    assert rows(first) == [1, 1, 1, 1] and rows(second) == [1, 1, 1, 1]

    call_command("reset_kpi_scores", "--workspace", first.slug, "--yes", stdout=StringIO())
    assert rows(first) == [0, 0, 0, 0]
    assert rows(second) == [1, 1, 1, 1]

    call_command("reset_kpi_scores", "--workspace", second.slug, "--yes", "--keep-points", stdout=StringIO())
    assert rows(second) == [0, 0, 0, 1]
