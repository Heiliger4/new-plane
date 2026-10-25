"""Standard scales shared by every KPI template. These are read-only reference values."""

# Escaped bug severity -> percentage deducted from the Testing & QA score
BUG_SEVERITIES = [
    {"severity": "Critical", "deduction": 50, "description": "Escaped production crash / blocker"},
    {"severity": "Major", "deduction": 35, "description": "Significant feature defect or regression"},
    {"severity": "Minor", "deduction": 20, "description": "Non-blocking UI alignment or edge case"},
    {"severity": "Feature", "deduction": 5, "description": "Valid scope addition / minor cosmetic"},
    {"severity": "Info", "deduction": 0, "description": "Informational log or clarification"},
]
BUG_DEDUCTIONS = {item["severity"].lower(): item["deduction"] for item in BUG_SEVERITIES}

# Production incident severity -> points deducted from the Production Stability score
INCIDENT_DEDUCTIONS = {"critical": 25, "major": 10, "minor": 5}

# The five-tag scale used for every rating dimension
RATING_SCALE = [
    {"label": "Excellent", "score": 100},
    {"label": "Strong", "score": 80},
    {"label": "Satisfactory", "score": 60},
    {"label": "Needs Improvement", "score": 40},
    {"label": "Unsatisfactory", "score": 20},
]
RATING_CADENCE_DAYS = 15

DEFAULT_SCHEDULE_RULES = {"day_cost_rate": 2, "bonus_active": True, "penalty_active": True}
MAX_DAY_COST_RATE = 10
