"""
The calculation mutex. Only one KPI calculation may run per workspace at a time, whether it was
started by a person or by the midnight schedule. The lock lives in Redis with a 30 minute TTL, so a
crashed calculation never blocks the next one for longer than that.
"""

# Python imports
import json
import os
import socket

# Django imports
from django.utils import timezone

# Module imports
from plane.settings.redis import redis_instance

LOCK_KEY = "kpi_calculation_lock"
LOCK_TTL_SECONDS = 30 * 60

# Compare-and-delete, so a run never releases a lock that expired and was taken by another run
RELEASE_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""


def lock_key(workspace_id):
    return f"{LOCK_KEY}:{workspace_id}"


def acquire_lock(workspace_id, trigger, run_id=None):
    """The lock payload when acquired, None when another calculation holds it."""
    payload = json.dumps(
        {
            "process_id": f"{socket.gethostname()}:{os.getpid()}",
            "start_time": timezone.now().isoformat(),
            "trigger_type": trigger,
            "run_id": str(run_id) if run_id else None,
        }
    )
    if redis_instance().set(lock_key(workspace_id), payload, nx=True, ex=LOCK_TTL_SECONDS):
        return payload
    return None


def release_lock(workspace_id, payload):
    redis_instance().eval(RELEASE_SCRIPT, 1, lock_key(workspace_id), payload)


def current_lock(workspace_id):
    raw = redis_instance().get(lock_key(workspace_id))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return {"trigger_type": "unknown"}
