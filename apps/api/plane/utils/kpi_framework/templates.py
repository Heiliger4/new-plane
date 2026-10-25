"""
The KPI template registry. A template names the dimensions it scores and their default weights;
each teamspace picks one template, and each workspace versions the weights of the templates it uses.

To add a template, call `register_template(KPITemplate(...))` with formula keys from
plane.utils.kpi_framework.dimensions. Enabled default weights must add up to 100. A template
registered without dimensions is a catalog placeholder until its dimensions are defined. Workspaces can
also create their own templates from the UI (see plane.utils.kpi_framework.catalog); those start
from one of these.
"""

# Python imports
from dataclasses import dataclass, field

# Module imports
from .constants import DEFAULT_SCHEDULE_RULES
from .dimensions import FORMULA_REGISTRY

# The template every new teamspace starts with; it can never be removed from the registry
DEFAULT_TEMPLATE_KEY = "development"


@dataclass(frozen=True)
class TemplateDimension:
    key: str
    weight: int
    enabled: bool = True


@dataclass(frozen=True)
class KPITemplate:
    key: str
    name: str
    description: str
    dimensions: tuple
    schedule_rules: dict = field(default_factory=lambda: dict(DEFAULT_SCHEDULE_RULES))
    is_system: bool = False

    # Workspace templates created from the UI; registered templates are presets
    is_custom: bool = False
    base_template_key: str = ""

    def default_dimension_config(self):
        return [core_dimension(dimension.key, dimension.weight, dimension.enabled) for dimension in self.dimensions]

    @property
    def is_configured(self):
        """Placeholders are listed in the catalog but have no dimensions yet, so nothing can score with them."""
        return bool(self.dimensions)

    def core_keys(self):
        return [dimension.key for dimension in self.dimensions]

    def describe(self):
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "is_system": self.is_system,
            "is_custom": self.is_custom,
            "is_configured": self.is_configured,
            "base_template_key": self.base_template_key or None,
            "default_schedule_rules": dict(self.schedule_rules),
        }


def core_dimension(formula_key, weight, enabled=True):
    """A version dimension entry for a template's built-in dimension (its key is the formula key)."""
    formula = FORMULA_REGISTRY[formula_key]
    return {
        "key": formula_key,
        "formula": formula_key,
        "label": formula.label,
        "short_label": formula.short_label or formula.label,
        "description": formula.description,
        "is_core": True,
        "weight": weight if enabled else 0,
        "enabled": enabled,
        "last_enabled_weight": weight,
    }


TEMPLATE_REGISTRY = {}


def register_template(template):
    if template.key in TEMPLATE_REGISTRY:
        raise ValueError(f"KPI template '{template.key}' is already registered")
    unknown = [dimension.key for dimension in template.dimensions if dimension.key not in FORMULA_REGISTRY]
    if unknown:
        raise ValueError(f"KPI template '{template.key}' uses unknown dimensions: {', '.join(unknown)}")
    total = sum(dimension.weight for dimension in template.dimensions if dimension.enabled)
    if template.dimensions and total != 100:
        raise ValueError(f"KPI template '{template.key}' enabled weights add up to {total}, not 100")
    TEMPLATE_REGISTRY[template.key] = template
    return template


def get_template(key):
    return TEMPLATE_REGISTRY.get(key)


def list_templates():
    return list(TEMPLATE_REGISTRY.values())


register_template(
    KPITemplate(
        key=DEFAULT_TEMPLATE_KEY,
        name="Development Team KPI",
        description="Engineers building and shipping product features.",
        is_system=True,
        dimensions=(
            TemplateDimension("delivery", 20),
            TemplateDimension("engineering_quality", 20),
            TemplateDimension("testing", 15),
            TemplateDimension("stability", 20),
            TemplateDimension("security", 10),
            TemplateDimension("collaboration", 15),
        ),
    )
)

register_template(
    KPITemplate(
        key="qa",
        name="QA & Testing Specialist KPI",
        description="QA engineers owning test automation and release quality.",
        # Placeholder: listed in the catalog, not configured yet
        dimensions=(),
    )
)

register_template(
    KPITemplate(
        key="product_owner",
        name="Product Owner KPI",
        description="Product owners scoping, prioritising and accepting work.",
        # Placeholder: listed in the catalog, not configured yet
        dimensions=(),
    )
)

register_template(
    KPITemplate(
        key="devops",
        name="DevOps & Cloud Reliability KPI",
        description="Platform and infrastructure engineers keeping production healthy.",
        # Placeholder: listed in the catalog, not configured yet
        dimensions=(),
    )
)
