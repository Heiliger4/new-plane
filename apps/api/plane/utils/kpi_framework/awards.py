"""
Employee of the Month, one per global teamspace. Each global team is ranked on its own (Frontend people
against Frontend people, Backend against Backend), using the KPI scores of the project teamspaces that
belong to that global team. A person's best score among those teamspaces is the one that counts.
"""

# Python imports
from datetime import timedelta

# Django imports
from django.db.models import Q

# Module imports
from plane.db.models import GlobalTeam, KPIScoreSnapshot

from .engine import latest_run, month_bounds


def global_team_ranking(run, global_team_id, limit=None):
    """Members of one global team ranked by their best score in its project teamspaces for `run`."""
    rows, seen = [], set()
    snapshots = (
        KPIScoreSnapshot.objects.filter(run=run)
        .filter(Q(global_team_id=global_team_id) | Q(team__global_team_id=global_team_id))
        .select_related("team", "team__project")
        .order_by("-overall_score", "created_at")
    )
    for snapshot in snapshots:
        if snapshot.member_id in seen:
            continue
        seen.add(snapshot.member_id)
        rows.append(snapshot)
        if limit and len(rows) >= limit:
            break
    return rows


def employee_of_the_month(workspace_id, today, month=None, leaders_limit=5):
    """
    The winner of every global team. Without `month` it is last month's result, or this month's leader
    marked provisional while last month has no calculation. Returns (period_start, is_provisional, winners)
    where winners maps each global team to its top snapshot (or None), how many people were ranked and this
    month's leaders so far.
    """
    current_start = month_bounds(today)[0]
    if month is not None:
        period_start = month_bounds(month)[0]
        run = latest_run(workspace_id, period_start)
    else:
        period_start = month_bounds(current_start - timedelta(days=1))[0]
        run = latest_run(workspace_id, period_start)
        if run is None:
            period_start = current_start
            run = latest_run(workspace_id, period_start)
    is_provisional = period_start >= current_start

    # this month's standings so far, for the live top list next to the winner
    live_run = run if period_start == current_start else latest_run(workspace_id, current_start)

    winners = []
    for global_team in GlobalTeam.objects.filter(workspace_id=workspace_id):
        ranking = global_team_ranking(run, global_team.id) if run else []
        leaders = global_team_ranking(live_run, global_team.id, limit=leaders_limit) if live_run else []
        winners.append(
            {
                "global_team": global_team,
                "winner": ranking[0] if ranking else None,
                "ranked": len(ranking),
                "leaders": leaders,
            }
        )
    return period_start, is_provisional, winners
