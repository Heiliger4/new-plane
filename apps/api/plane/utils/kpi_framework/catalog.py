"""
What a workspace can choose from: the registered templates plus the ones it created.
"""

# Python imports
from dataclasses import replace

# Django imports

# Module imports
from plane.db.models import KPICustomTemplate

from .templates import DEFAULT_TEMPLATE_KEY, get_template, list_templates


def custom_template(row):
    base = get_template(row.base_template_key) or get_template(DEFAULT_TEMPLATE_KEY)
    return replace(
        base,
        key=row.key,
        name=row.name,
        description=row.description,
        is_system=False,
        is_custom=True,
        base_template_key=base.key,
    )


def resolve_template(workspace_id, key):
    """A registered template, or one the workspace created; None when the key is unknown."""
    template = get_template(key)
    if template is not None:
        return template
    row = KPICustomTemplate.objects.filter(workspace_id=workspace_id, key=key).first()
    return custom_template(row) if row else None


def resolve_template_or_default(workspace_id, key):
    """The template to score with; unknown keys and unconfigured placeholders fall back to the default."""
    template = resolve_template(workspace_id, key)
    return template if template and template.is_configured else get_template(DEFAULT_TEMPLATE_KEY)


def workspace_templates(workspace_id):
    return list_templates() + [
        custom_template(row) for row in KPICustomTemplate.objects.filter(workspace_id=workspace_id)
    ]
