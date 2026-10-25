"""Versioned weights for KPI templates: branching, weight balancing, enforcement and resolution."""

# Python imports
import copy
import re

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import KPITemplateVersion, KPIVersionStatus

from .constants import DEFAULT_SCHEDULE_RULES, MAX_DAY_COST_RATE
from .dimensions import FORMULA_REGISTRY
from .templates import core_dimension

INITIAL_VERSION = "v1.0"
VERSION_PATTERN = re.compile(r"^v(\d+)\.(\d+)$")


class VersionError(Exception):
    pass


def enabled_total(dimensions):
    return sum(int(dimension["weight"]) for dimension in dimensions if dimension["enabled"])


def align_dimensions(template, dimensions):
    """
    The stored dimensions, normalised: entries whose formula is no longer registered are dropped, and
    a template's built-in dimensions that are missing come back disabled. Stored order is kept.
    """
    aligned = []
    seen = set()
    for stored in dimensions or []:
        key = stored.get("key")
        formula_key = stored.get("formula") or key
        formula = FORMULA_REGISTRY.get(formula_key)
        if not key or key in seen or formula is None:
            continue
        seen.add(key)
        enabled = bool(stored.get("enabled", True))
        weight = int(stored.get("weight", 0)) if enabled else 0
        is_core = key in template.core_keys()
        description = stored.get("description")
        aligned.append(
            {
                "key": key,
                "formula": formula_key,
                "label": str(stored.get("label") or formula.label),
                "short_label": str(stored.get("short_label") or stored.get("label") or formula.short_label),
                "description": str(formula.description if description is None else description),
                "is_core": is_core,
                "weight": weight,
                "enabled": enabled,
                "last_enabled_weight": int(stored.get("last_enabled_weight") or weight or 0),
            }
        )
    for template_dimension in template.dimensions:
        if template_dimension.key not in seen:
            entry = core_dimension(template_dimension.key, template_dimension.weight, enabled=False)
            aligned.append(entry)
    return aligned


def rating_dimensions(template, version):
    """The enabled dimensions of a version that are scored from lead / director ratings."""
    return [
        dimension
        for dimension in align_dimensions(template, version.dimensions if version else [])
        if dimension["enabled"] and FORMULA_REGISTRY[dimension["formula"]].is_rating
    ]


def distribute(total, shares):
    """Split `total` integer points across `shares` proportionally, using largest remainders."""
    share_sum = sum(shares)
    if not shares:
        return []
    if share_sum <= 0:
        shares = [1] * len(shares)
        share_sum = len(shares)
    exact = [total * share / share_sum for share in shares]
    result = [int(value) for value in exact]
    remainder = total - sum(result)
    order = sorted(range(len(shares)), key=lambda index: exact[index] - result[index], reverse=True)
    for index in order[:remainder]:
        result[index] += 1
    return result


def auto_balance(dimensions):
    """Scale the enabled weights so they add up to exactly 100."""
    dimensions = copy.deepcopy(dimensions)
    enabled = [dimension for dimension in dimensions if dimension["enabled"]]
    for dimension, weight in zip(enabled, distribute(100, [int(dimension["weight"]) for dimension in enabled])):
        dimension["weight"] = weight
        dimension["last_enabled_weight"] = weight
    return dimensions


def spread_difference(dimensions, changed_keys):
    """
    Bring the enabled weights back to exactly 100 after some were edited: the edited weights stay as typed and
    what they freed (or took) is shared equally by the other enabled dimensions. A dimension never goes below 0;
    when the others can't absorb it all, everything is scaled to 100 instead.
    """
    dimensions = copy.deepcopy(dimensions)
    others = [item for item in dimensions if item["enabled"] and item["key"] not in changed_keys]
    difference = 100 - enabled_total(dimensions)
    if difference == 0:
        return dimensions
    if not others:
        return auto_balance(dimensions)
    while difference != 0:
        # those that can still take a share: anyone when adding, only those above 0 when taking away
        able = [item for item in others if difference > 0 or int(item["weight"]) > 0]
        if not able:
            return auto_balance(dimensions)
        share, extra = divmod(abs(difference), len(able))
        step = 1 if difference > 0 else -1
        for index, item in enumerate(able):
            amount = share + (1 if index < extra else 0)
            if step < 0:
                amount = min(amount, int(item["weight"]))
            item["weight"] = int(item["weight"]) + step * amount
            difference -= step * amount
    for item in others:
        if item["weight"] > 0:
            item["last_enabled_weight"] = item["weight"]
    return dimensions


def disable_dimension(dimensions, key):
    dimensions = copy.deepcopy(dimensions)
    target = next((dimension for dimension in dimensions if dimension["key"] == key), None)
    if target is None or not target["enabled"]:
        return dimensions
    if sum(1 for dimension in dimensions if dimension["enabled"]) <= 1:
        raise VersionError("At least one dimension must stay enabled.")
    target["last_enabled_weight"] = int(target["weight"]) or int(target.get("last_enabled_weight") or 0)
    target["weight"] = 0
    target["enabled"] = False
    return auto_balance(dimensions)


def enable_dimension(dimensions, key):
    dimensions = copy.deepcopy(dimensions)
    target = next((dimension for dimension in dimensions if dimension["key"] == key), None)
    if target is None or target["enabled"]:
        return dimensions
    others = [dimension for dimension in dimensions if dimension["enabled"]]
    restored = int(target.get("last_enabled_weight") or 0) or round(100 / (len(others) + 1))
    restored = max(1, min(restored, 100 - len(others)))
    target["enabled"] = True
    target["weight"] = restored
    for dimension, weight in zip(
        others, distribute(100 - restored, [int(dimension["weight"]) for dimension in others])
    ):
        dimension["weight"] = weight
    return dimensions


def validate_weights(dimensions):
    for dimension in dimensions:
        weight = dimension.get("weight")
        if not isinstance(weight, int) or isinstance(weight, bool) or weight < 0 or weight > 100:
            raise VersionError("Each weight must be a whole number between 0 and 100.")
    if not any(dimension["enabled"] for dimension in dimensions):
        raise VersionError("At least one dimension must stay enabled.")


def clean_schedule_rules(rules, base=None):
    merged = {**DEFAULT_SCHEDULE_RULES, **(base or {}), **(rules or {})}
    try:
        rate = float(merged["day_cost_rate"])
    except (TypeError, ValueError):
        raise VersionError("The day cost rate must be a number.")
    if rate < 0 or rate > MAX_DAY_COST_RATE:
        raise VersionError(f"The day cost rate must be between 0 and {MAX_DAY_COST_RATE}.")
    return {
        "day_cost_rate": int(rate) if rate.is_integer() else rate,
        "bonus_active": bool(merged["bonus_active"]),
        "penalty_active": bool(merged["penalty_active"]),
    }


def get_versions(workspace_id, template_key):
    return list(
        KPITemplateVersion.objects.filter(workspace_id=workspace_id, template_key=template_key).order_by("created_at")
    )


def ensure_versions(workspace_id, template):
    """A workspace's versions of a template, creating the v1.0 active version from the defaults if none exist."""
    versions = get_versions(workspace_id, template.key)
    if versions:
        return versions
    with transaction.atomic():
        version, _ = KPITemplateVersion.objects.get_or_create(
            workspace_id=workspace_id,
            template_key=template.key,
            version=INITIAL_VERSION,
            defaults={
                "status": KPIVersionStatus.ACTIVE,
                "enforced_date": timezone.localdate(),
                "notes": "Created from the template defaults.",
                "dimensions": template.default_dimension_config(),
                "schedule_rules": clean_schedule_rules(template.schedule_rules),
            },
        )
    return [version]


def active_version(versions):
    return next((version for version in versions if version.status == KPIVersionStatus.ACTIVE), None)


def next_version_label(versions, base_label):
    """v2.0 -> v2.1; skips labels already taken under the same major number."""
    match = VERSION_PATTERN.match(base_label or "")
    major = int(match.group(1)) if match else 1
    minors = [
        int(found.group(2))
        for found in (VERSION_PATTERN.match(version.version) for version in versions)
        if found and int(found.group(1)) == major
    ]
    return f"v{major}.{max(minors, default=0) + 1}"


def branch_draft(template, versions, base):
    version = KPITemplateVersion.objects.create(
        workspace_id=base.workspace_id,
        template_key=template.key,
        version=next_version_label(versions, base.version),
        status=KPIVersionStatus.DRAFT,
        enforced_date=None,
        notes=f"Branched from {base.version}.",
        dimensions=align_dimensions(template, copy.deepcopy(base.dimensions)),
        schedule_rules=clean_schedule_rules(base.schedule_rules),
    )
    return version


def clean_text(value, field, max_length, required=False):
    text = str(value or "").strip()
    if required and not text:
        raise VersionError(f"The dimension {field} is required.")
    if len(text) > max_length:
        raise VersionError(f"The dimension {field} must be at most {max_length} characters.")
    return text


def new_dimension(dimensions, data):
    """A custom dimension entry from the Add Dimension form."""
    if not isinstance(data, dict):
        raise VersionError("The new dimension must be an object.")
    label = clean_text(data.get("label"), "name", 100, required=True)
    formula = FORMULA_REGISTRY.get(data.get("formula"))
    if formula is None:
        raise VersionError("Choose one of the available calculation formulas.")
    key = slugify(data.get("key") or label)
    if not key:
        raise VersionError("The dimension key must contain letters or numbers.")
    if any(dimension["key"] == key for dimension in dimensions):
        raise VersionError(f"A dimension with the key '{key}' already exists in this version.")
    weight = data.get("weight", 0)
    if not isinstance(weight, int) or isinstance(weight, bool) or weight < 0 or weight > 100:
        raise VersionError("Each weight must be a whole number between 0 and 100.")
    return {
        "key": key,
        "formula": formula.key,
        "label": label,
        "short_label": clean_text(data.get("short_label"), "short label", 40) or label,
        "description": clean_text(data.get("description"), "description", 500) or formula.description,
        "is_core": False,
        "weight": weight,
        "enabled": True,
        "last_enabled_weight": weight,
    }


def slugify(value):
    key = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")[:64]
    return f"d_{key}"[:64] if key and not key[0].isalpha() else key


def apply_changes(template, version, data):
    """Validate and apply dimension / rule / note changes to a draft in memory."""
    dimensions = align_dimensions(template, version.dimensions)
    if data.get("add_dimension") is not None:
        dimensions.append(new_dimension(dimensions, data["add_dimension"]))
    if data.get("remove_dimension"):
        target = next((item for item in dimensions if item["key"] == data["remove_dimension"]), None)
        if target is None:
            raise VersionError("That dimension is not part of this version.")
        if target["is_core"]:
            raise VersionError("Built-in dimensions of a template can be disabled but not removed.")
        dimensions = [item for item in dimensions if item["key"] != target["key"]]
        if not any(item["enabled"] for item in dimensions):
            raise VersionError("At least one dimension must stay enabled.")
    edited_weights = set()
    if "dimensions" in data:
        incoming = {item.get("key"): item for item in data["dimensions"] or [] if isinstance(item, dict)}
        for key, change in incoming.items():
            dimension = next((item for item in dimensions if item["key"] == key), None)
            if dimension is None:
                raise VersionError(f"'{key}' is not a dimension of this version.")
            if "enabled" in change and bool(change["enabled"]) != dimension["enabled"]:
                dimensions = (enable_dimension if change["enabled"] else disable_dimension)(dimensions, key)
                dimension = next(item for item in dimensions if item["key"] == key)
            if "label" in change:
                dimension["label"] = clean_text(change["label"], "name", 100, required=True)
            if "short_label" in change:
                dimension["short_label"] = clean_text(change["short_label"], "short label", 40) or dimension["label"]
            if "description" in change:
                dimension["description"] = clean_text(change["description"], "description", 500)
            if "weight" in change and dimension["enabled"]:
                if change["weight"] != dimension["weight"]:
                    edited_weights.add(key)
                dimension["weight"] = change["weight"]
                if isinstance(change["weight"], int) and change["weight"] > 0:
                    dimension["last_enabled_weight"] = change["weight"]
    validate_weights(dimensions)
    if edited_weights and not data.get("auto_balance") and enabled_total(dimensions) != 100:
        # Changing a weight hands what it freed (or took) equally to the other dimensions, so the total stays 100%
        dimensions = spread_difference(dimensions, edited_weights)
    # Saving more than 100% is never kept: the enabled weights are scaled back to exactly 100%
    version.rebalanced = not data.get("auto_balance") and enabled_total(dimensions) > 100
    if data.get("auto_balance") or version.rebalanced:
        dimensions = auto_balance(dimensions)
    version.dimensions = dimensions
    if "schedule_rules" in data:
        version.schedule_rules = clean_schedule_rules(data["schedule_rules"], base=version.schedule_rules)
    if "notes" in data:
        version.notes = str(data["notes"] or "")[:2000]
    return version


def update_version(template, versions, version, data):
    """
    Edit a version. Drafts change in place; active and historical versions branch a new draft first.
    The returned version's `rebalanced` is True when the change pushed the weights over 100% and they were scaled.
    """
    with transaction.atomic():
        branched = version.status != KPIVersionStatus.DRAFT
        target = branch_draft(template, versions, version) if branched else version
        apply_changes(template, target, data)
        target.save()
    return target, branched


def enforce_version(versions, version):
    if version.status != KPIVersionStatus.DRAFT:
        raise VersionError("Only a draft version can be enforced.")
    validate_weights(version.dimensions)
    total = enabled_total(version.dimensions)
    if total != 100:
        raise VersionError(f"Enabled weights add up to {total}%. They must add up to exactly 100% to enforce.")
    with transaction.atomic():
        KPITemplateVersion.objects.filter(
            workspace_id=version.workspace_id,
            template_key=version.template_key,
            status=KPIVersionStatus.ACTIVE,
        ).update(status=KPIVersionStatus.HISTORICAL)
        version.status = KPIVersionStatus.ACTIVE
        version.enforced_date = timezone.localdate()
        version.save(update_fields=["status", "enforced_date", "updated_at"])
    return version


def resolve_version(versions, day):
    """
    The version that governs work starting on `day`: the latest enforced version whose enforced date
    is on or before it. Work that predates every version is scored with the earliest one.
    """
    enforced = sorted(
        (version for version in versions if version.status != KPIVersionStatus.DRAFT and version.enforced_date),
        key=lambda version: (version.enforced_date, version.created_at),
    )
    if not enforced:
        return None
    if day is None:
        return active_version(versions) or enforced[-1]
    resolved = enforced[0]
    for version in enforced:
        if version.enforced_date <= day:
            resolved = version
    return resolved
