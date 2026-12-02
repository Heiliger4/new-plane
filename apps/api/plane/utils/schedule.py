"""
Start and due dates may carry a time of day (`start_time`, `target_time`) on work items, drafts and modules.

The times are optional and wall-clock, like the dates themselves: the dates stay the source of truth for filters,
ordering, overdue checks and deadlines, and a time only makes a date more precise.
"""

# Third party imports
from rest_framework import serializers

PAIRS = (("start_date", "start_time", "start"), ("target_date", "target_time", "due"))


def apply_schedule_rules(attrs, instance=None):
    """
    Check and tidy a create/update's dates and times, reading what the update leaves out from `instance`:
    - clearing a date clears its time;
    - a time needs a date;
    - on the same day, the start time can't be after the due time.
    Raises a ValidationError; returns `attrs`.
    """

    def current(field):
        if field in attrs:
            return attrs[field]
        return getattr(instance, field, None) if instance is not None else None

    for date_field, time_field, label in PAIRS:
        if date_field in attrs and attrs[date_field] is None and current(time_field) is not None:
            attrs[time_field] = None
        if current(time_field) is not None and current(date_field) is None:
            raise serializers.ValidationError({time_field: f"Set a {label} date before its time."})

    start_date, target_date = current("start_date"), current("target_date")
    start_time, target_time = current("start_time"), current("target_time")
    if start_date and target_date and start_date == target_date and start_time and target_time:
        if start_time > target_time:
            raise serializers.ValidationError("The start time can't be after the due time on the same day.")
    return attrs
