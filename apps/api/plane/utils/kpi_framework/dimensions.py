"""
The formula registry. A formula turns one slice of a member's data into a raw 0-100+ score.
A version's dimensions each name a formula: templates start from the built-in dimensions below
(whose formula key is also their dimension key), and admins can add more dimensions to a version
that reuse any registered formula. Adding a formula is one registered class here.
"""

# Python imports
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

# Module imports
from .constants import BUG_DEDUCTIONS, INCIDENT_DEDUCTIONS

TWO_PLACES = Decimal("0.01")


def quantize(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class DataSource:
    WORK_ITEMS = "work_items"
    RATING = "rating"
    ISSUE_TRACKER = "issue_tracker"
    INCIDENT_MANAGEMENT = "incident_management"
    SECURITY_SCANNER = "security_scanner"


@dataclass
class DimensionScore:
    score: Decimal
    inputs: dict = field(default_factory=dict)
    # False when the member had nothing to measure and the score is a stated default
    has_data: bool = True


@dataclass
class ScoringContext:
    """Everything a dimension may read for one member in one teamspace and period."""

    member_id: str
    team_id: str
    period_start: object
    period_end: object
    # Completed work items with their delivery points (see engine.work_item_points)
    work_items: list = field(default_factory=list)
    # dimension key -> latest KPIMemberRating (or None)
    ratings: dict = field(default_factory=dict)
    # data source -> list of records from the external system
    external: dict = field(default_factory=dict)


class KPIDimension:
    key = ""
    label = ""
    short_label = ""
    description = ""
    formula = ""
    source = DataSource.WORK_ITEMS
    # Rating dimensions are scored from a lead's (or director's) periodic rating
    is_rating = False
    rating_cadence_days = None
    default_rating = None

    def score(self, context, config):
        """Raw score for the dimension `config` (a version's dimension entry) of the member in `context`."""
        raise NotImplementedError

    def describe(self):
        return {
            "key": self.key,
            "label": self.label,
            "short_label": self.short_label or self.label,
            "description": self.description,
            "formula": self.formula,
            "source": self.source,
            "is_rating": self.is_rating,
            "rating_cadence_days": self.rating_cadence_days,
            "default_rating": self.default_rating,
        }


FORMULA_REGISTRY = {}


def register_formula(cls):
    instance = cls()
    if not instance.key:
        raise ValueError(f"{cls.__name__} needs a key")
    if instance.key in FORMULA_REGISTRY:
        raise ValueError(f"Formula '{instance.key}' is already registered")
    FORMULA_REGISTRY[instance.key] = instance
    return cls


def get_formula(key):
    return FORMULA_REGISTRY.get(key)


@register_formula
class DeliveryDimension(KPIDimension):
    key = "delivery"
    label = "Delivery & Predictability"
    short_label = "Delivery"
    description = "Planned end date against actual completion of weighted work items, in working days."
    formula = "Σ net points ÷ Σ base points × 100, net = base + early days × rate − late days × rate"
    source = DataSource.WORK_ITEMS

    def score(self, context, config):
        base = sum(Decimal(str(item["base_points"])) for item in context.work_items)
        net = sum(Decimal(str(item["net_points"])) for item in context.work_items)
        if base <= 0:
            return DimensionScore(score=quantize(0), inputs={"completed_count": 0}, has_data=False)
        return DimensionScore(
            score=quantize(net / base * 100),
            inputs={
                "completed_count": len(context.work_items),
                "base_points": str(quantize(base)),
                "net_points": str(quantize(net)),
            },
        )


class RatingDimension(KPIDimension):
    source = DataSource.RATING
    is_rating = True
    rating_cadence_days = 15

    def score(self, context, config):
        rating = context.ratings.get(config["key"])
        if rating is None:
            return DimensionScore(
                score=quantize(self.default_rating), inputs={"default_rating": self.default_rating}, has_data=False
            )
        return DimensionScore(
            score=quantize(rating.score),
            inputs={
                "rating": rating.score,
                "rated_by": str(rating.rater_id) if rating.rater_id else None,
                "rated_at": rating.rated_at.isoformat(),
            },
        )


@register_formula
class EngineeringQualityDimension(RatingDimension):
    key = "engineering_quality"
    label = "Engineering Quality"
    short_label = "Quality"
    description = "Code quality, maintainability, review thoroughness and standards, rated by the lead."
    formula = "Latest rating percentage (every 15 days)"
    default_rating = 80


@register_formula
class TestingDimension(KPIDimension):
    key = "testing"
    label = "Testing & QA Effectiveness"
    short_label = "Testing"
    description = "Escaped bugs attributed to the member in the issue tracker, by severity."
    formula = "max(0, 100 − Σ bugs × severity deduction)"
    source = DataSource.ISSUE_TRACKER

    def score(self, context, config):
        counts = {severity: 0 for severity in BUG_DEDUCTIONS}
        for issue in context.external.get(self.source, []):
            severity = str(issue.get("severity", "")).lower()
            if severity in counts:
                counts[severity] += 1
        deduction = sum(count * BUG_DEDUCTIONS[severity] for severity, count in counts.items())
        return DimensionScore(
            score=quantize(max(0, 100 - deduction)),
            inputs={"bugs_by_severity": counts, "deduction": deduction},
            has_data=sum(counts.values()) > 0,
        )


@register_formula
class ProductionStabilityDimension(KPIDimension):
    key = "stability"
    label = "Production Stability"
    short_label = "Stability"
    description = "Production incidents attributed to the member, by severity."
    formula = "max(0, 100 − critical × 25 − major × 10 − minor × 5)"
    source = DataSource.INCIDENT_MANAGEMENT

    def score(self, context, config):
        counts = {severity: 0 for severity in INCIDENT_DEDUCTIONS}
        for incident in context.external.get(self.source, []):
            severity = str(incident.get("severity", "")).lower()
            if severity in counts:
                counts[severity] += 1
        deduction = sum(count * INCIDENT_DEDUCTIONS[severity] for severity, count in counts.items())
        return DimensionScore(
            score=quantize(max(0, 100 - deduction)),
            inputs={"incidents_by_severity": counts, "deduction": deduction},
            has_data=sum(counts.values()) > 0,
        )


@register_formula
class SecurityDimension(KPIDimension):
    key = "security"
    label = "Security & Reliability"
    short_label = "Security"
    description = "Average audit pass rate of SAST, DAST and dependency scans of the member's code."
    formula = "average audit pass rate %"
    source = DataSource.SECURITY_SCANNER

    def score(self, context, config):
        rates = []
        for scan in context.external.get(self.source, []):
            try:
                rates.append(Decimal(str(scan.get("auditPassRate"))))
            except (ArithmeticError, ValueError, TypeError):
                continue
        if not rates:
            return DimensionScore(score=quantize(100), inputs={"scan_count": 0}, has_data=False)
        average = sum(rates) / len(rates)
        return DimensionScore(
            score=quantize(min(Decimal(100), max(Decimal(0), average))),
            inputs={"scan_count": len(rates), "average_pass_rate": str(quantize(average))},
        )


@register_formula
class CollaborationDimension(RatingDimension):
    key = "collaboration"
    label = "Collaboration & Ownership"
    short_label = "Collaboration"
    description = "Peer reviews, unblocking others, documentation, mentorship and ownership, rated by the lead."
    formula = "Latest rating percentage (every 15 days)"
    default_rating = 60


@register_formula
class LeadRatingFormula(RatingDimension):
    """A general rating for dimensions admins add themselves, e.g. Communication or Mentorship."""

    key = "lead_rating"
    label = "Lead rating"
    short_label = "Rating"
    description = "Rated by the lead (members) or the director (lead) on the five-step scale."
    formula = "Latest rating percentage (every 15 days)"
    default_rating = 60
