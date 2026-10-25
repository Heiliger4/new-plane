"""Working-day arithmetic. Saturdays and Sundays never count towards schedule variance."""

# Python imports
from datetime import timedelta


def is_working_day(day):
    return day.weekday() < 5


def count_working_days(start, end):
    """Working days from `start` to `end`, both inclusive. A Friday to Tuesday span is 3."""
    if start is None or end is None or end < start:
        return 0
    total_days = (end - start).days + 1
    full_weeks, remainder = divmod(total_days, 7)
    count = full_weeks * 5
    for offset in range(remainder):
        if is_working_day(start + timedelta(days=full_weeks * 7 + offset)):
            count += 1
    return count


def schedule_variance_days(planned_end, completed):
    """
    Signed working days between the planned end and the actual completion: positive when early,
    negative when late, 0 when on time or when either date is missing. A weekend sitting between
    the two dates is never counted, so finishing on Monday a task due on Friday is one day late.
    """
    if planned_end is None or completed is None or planned_end == completed:
        return 0
    if completed < planned_end:
        return count_working_days(completed + timedelta(days=1), planned_end)
    return -count_working_days(planned_end + timedelta(days=1), completed)
