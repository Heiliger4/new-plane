"""Input validation for QA test management. Responses are built in plane.app.views.qa.helpers."""

import re
from uuid import UUID

from rest_framework import serializers

from plane.db.models import (
    QaDefectStatus,
    QaOption,
    QaProjectSettings,
    QaResultValue,
    QaTestRun,
    QaTracker,
    QaWorkspaceSettings,
    State,
)

# a video link (Jam, Loom, YouTube, Google Drive ...): any https address
JAM_URL = re.compile(r"^https://[^\s/?#@]+\.[^\s/?#@]+(?:[/?#]\S*)?$")

BUG_FIELDS = [
    "steps",
    "expected",
    "actual",
    "evidence",
    "found_in_build",
    "environment",
    "assignee",
    "labels",
    "priority",
]


class QaSettingsSerializer(serializers.ModelSerializer):
    """What a project sets for itself: the case ID prefix, and where "Add to defect" shows on work items."""

    defect_from_work_item_state_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, max_length=100
    )

    class Meta:
        model = QaProjectSettings
        fields = ["case_id_prefix", "defect_from_work_item", "defect_from_work_item_state_ids"]

    def validate_defect_from_work_item_state_ids(self, value):
        ids = list(dict.fromkeys(str(state_id) for state_id in value))
        known = {
            str(state_id)
            for state_id in State.objects.filter(project_id=self.instance.project_id, pk__in=ids).values_list(
                "id", flat=True
            )
        }
        if set(ids) - known:
            raise serializers.ValidationError("Choose states of this project.")
        return ids

    def validate_case_id_prefix(self, value):
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{0,12}", value):
            raise serializers.ValidationError("Use up to 12 letters, digits, - or _.")
        return value


class QaWorkspaceSettingsSerializer(serializers.ModelSerializer):
    """The workspace's QA rules, the same for all its projects."""

    required_bug_fields = serializers.ListField(
        child=serializers.ChoiceField(choices=BUG_FIELDS), required=False, allow_empty=True
    )

    class Meta:
        model = QaWorkspaceSettings
        fields = [
            "bug_time_tracking",
            "evidence_jam_enabled",
            "evidence_play_inline",
            "evidence_images_enabled",
            "evidence_image_max_mb",
            "evidence_images_per_case",
            "evidence_required",
            "evidence_carry_to_bug",
            "required_bug_fields",
            "environments",
            "platforms",
        ]
        extra_kwargs = {
            "evidence_image_max_mb": {"min_value": 1, "max_value": 25},
            "evidence_images_per_case": {"min_value": 1, "max_value": 20},
        }

    environments = serializers.ListField(
        child=serializers.CharField(max_length=64, allow_blank=True), required=False, allow_empty=True, max_length=30
    )

    platforms = serializers.ListField(
        child=serializers.CharField(max_length=64, allow_blank=True), required=False, allow_empty=True, max_length=20
    )

    def validate_environments(self, value):
        """Trimmed, without blanks or repeats (case ignored), in the order given."""
        seen, result = set(), []
        for name in value:
            name = " ".join(name.split())
            if name and name.lower() not in seen:
                seen.add(name.lower())
                result.append(name)
        return result

    def validate_platforms(self, value):
        return self.validate_environments(value)

    def validate_required_bug_fields(self, value):
        # priority is always required on a bug
        return sorted(set(value) | {"priority"})


class QaServiceSerializer(serializers.Serializer):
    module_id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=255)
    remark = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    sort_order = serializers.FloatField(required=False)

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("A service needs a name.")
        return value


class QaSectionSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=500)
    sort_order = serializers.FloatField(required=False)


class QaTestCaseSerializer(serializers.Serializer):
    service_id = serializers.UUIDField(required=False)
    section_id = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=500)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    # a key of the workspace's severities, checked by the view
    category = serializers.CharField(max_length=32, required=False, allow_blank=True)
    automation = serializers.BooleanField(required=False)
    precondition = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    steps = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    expected_result = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    is_smoke = serializers.BooleanField(required=False)
    sort_order = serializers.FloatField(required=False)


class QaRunCreateSerializer(serializers.Serializer):
    module_id = serializers.UUIDField()
    name = serializers.CharField(max_length=255)
    scope = serializers.ChoiceField(choices=QaTestRun.Scope.choices, default=QaTestRun.Scope.ALL)
    source_run_id = serializers.UUIDField(required=False, allow_null=True)
    build = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    environment = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    # one run is made for each platform (Android, iOS ...); none: one run with no platform
    platforms = serializers.ListField(
        child=serializers.CharField(max_length=64), required=False, default=list, max_length=20
    )
    start = serializers.BooleanField(default=True)
    # [{"service_id": ..., "assigned_qa_id": ... or null}]
    services = serializers.ListField(child=serializers.DictField(), allow_empty=False)

    def validate(self, attrs):
        if attrs["scope"] == QaTestRun.Scope.NOT_PASSED and not attrs.get("source_run_id"):
            raise serializers.ValidationError({"source_run_id": "Choose the run whose not-passed cases to repeat."})
        return attrs


class QaRunUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, required=False)
    status = serializers.ChoiceField(choices=QaTestRun.Status.choices, required=False)
    build = serializers.CharField(max_length=255, required=False, allow_blank=True)
    environment = serializers.CharField(max_length=64, required=False, allow_blank=True)
    # per service: [{"service_id": ..., "assigned_qa_ids": [...], "case_ids": [...]}], each part optional. QA ids:
    # several split the service's cases in order. Case ids: exactly the cases it holds in the run (a service not yet
    # in the run joins). Services not sent are left alone.
    services = serializers.ListField(child=serializers.DictField(), required=False, max_length=500)

    def validate_services(self, value):
        rows = []
        for item in value:
            try:
                service_id = str(UUID(str(item.get("service_id"))))
                qa_ids = None
                if "assigned_qa_ids" in item or "assigned_qa_id" in item:
                    ids = item.get("assigned_qa_ids", [item.get("assigned_qa_id")])
                    if not isinstance(ids, list):
                        raise ValueError
                    qa_ids = list(dict.fromkeys(str(UUID(str(i))) for i in ids if i))
                case_ids = None
                if "case_ids" in item:
                    if not isinstance(item["case_ids"], list):
                        raise ValueError
                    case_ids = list(dict.fromkeys(str(UUID(str(i))) for i in item["case_ids"]))
            except (TypeError, ValueError, AttributeError):
                raise serializers.ValidationError("Each service needs a service_id, and QA ids or case ids as lists.")
            rows.append((service_id, qa_ids, case_ids))
        return rows


class QaResultUpdateSerializer(serializers.Serializer):
    # a key of the project's result values, checked by the view
    result = serializers.CharField(max_length=32, required=False)
    remark = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    assigned_qa_id = serializers.UUIDField(required=False, allow_null=True)


class QaJamEvidenceSerializer(serializers.Serializer):
    url = serializers.URLField(max_length=1000)
    caption = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_url(self, value):
        if not JAM_URL.match(value):
            raise serializers.ValidationError("Paste a video link that starts with https://")
        return value


class QaBugCreateSerializer(serializers.Serializer):
    """A bug raised from QA. With run_id and case_id it comes from that failed case; without, it was found outside."""

    run_id = serializers.UUIDField(required=False, allow_null=True)
    case_id = serializers.UUIDField(required=False, allow_null=True)
    module_id = serializers.UUIDField(required=False, allow_null=True)
    service_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000, default="")
    steps = serializers.CharField(required=False, allow_blank=True, max_length=20000, default="")
    expected_result = serializers.CharField(required=False, allow_blank=True, max_length=20000, default="")
    actual_result = serializers.CharField(required=False, allow_blank=True, max_length=20000, default="")
    # keys of the workspace's severities and priorities, checked by the view
    severity = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    priority = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    # keys of the workspace's QA labels
    labels = serializers.ListField(
        child=serializers.CharField(max_length=32), required=False, default=list, max_length=50
    )
    assignee_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=50)
    # the teamspace that has it now (QA, Backend ...); team_ids for several
    team_id = serializers.UUIDField(required=False, allow_null=True)
    # a help desk ticket: who called, how, and their account
    caller_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    caller_phone = serializers.CharField(max_length=64, required=False, allow_blank=True)
    caller_channel = serializers.CharField(max_length=32, required=False, allow_blank=True)
    caller_account = serializers.CharField(max_length=64, required=False, allow_blank=True)
    team_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=20)
    # the status it starts at (the tracker's default when not sent)
    status_id = serializers.UUIDField(required=False, allow_null=True)
    # images uploaded as QA evidence (file assets), added to the bug
    evidence_asset_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=20
    )
    found_in_build = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")
    environment = serializers.CharField(required=False, allow_blank=True, max_length=64, default="")
    evidence_urls = serializers.ListField(child=serializers.URLField(max_length=1000), required=False, default=list)
    # raised from a work item (Add to defect): that work item, and the service's test cases it covers
    source_issue_id = serializers.UUIDField(required=False, allow_null=True)
    # the work item only linked from the tracker's own form, not raised from it: its state doesn't matter
    link_only = serializers.BooleanField(required=False, default=False)
    case_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=500)

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("A bug needs a title.")
        return value

    def validate_evidence_urls(self, value):
        for url in value:
            if not JAM_URL.match(url):
                raise serializers.ValidationError("Paste video links that start with https://")
        return value

    def validate(self, attrs):
        if bool(attrs.get("run_id")) != bool(attrs.get("case_id")):
            raise serializers.ValidationError({"case_id": "Give both the run and the case, or neither."})
        return attrs


HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class QaResultValueSerializer(serializers.ModelSerializer):
    """A result value as the settings edit it. The key is made from the first label and never changes."""

    class Meta:
        model = QaResultValue
        fields = ["label", "description", "counts_as", "tone", "shortcut"]

    def validate_label(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give the result a name.")
        return value

    def validate_shortcut(self, value):
        value = value.strip().lower()
        if value and not re.fullmatch(r"[a-z]", value):
            raise serializers.ValidationError("A shortcut is one letter, a to z.")
        return value


class QaDefectStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = QaDefectStatus
        fields = ["name", "description", "kind", "color", "is_default"]

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give the status a name.")
        return value

    def validate_color(self, value):
        if not HEX_COLOR.match(value):
            raise serializers.ValidationError("A colour is written like #3A7BD5.")
        return value.upper()


class QaOrderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, max_length=200)


class QaBugUpdateSerializer(serializers.Serializer):
    """A bug's details to change (any of them), and/or a move to another status with a note for its history."""

    name = serializers.CharField(max_length=255, required=False)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    steps = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    expected_result = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    actual_result = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    severity = serializers.CharField(max_length=32, required=False, allow_blank=True)
    priority = serializers.CharField(max_length=32, required=False, allow_blank=True)
    labels = serializers.ListField(child=serializers.CharField(max_length=32), required=False, max_length=50)
    assignee_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=50)
    # the teamspace that has it now (QA, Backend ...); team_ids for several
    team_id = serializers.UUIDField(required=False, allow_null=True)
    # a help desk ticket: who called, how, and their account
    caller_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    caller_phone = serializers.CharField(max_length=64, required=False, allow_blank=True)
    caller_channel = serializers.CharField(max_length=32, required=False, allow_blank=True)
    caller_account = serializers.CharField(max_length=64, required=False, allow_blank=True)
    team_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=20)
    found_in_build = serializers.CharField(max_length=255, required=False, allow_blank=True)
    environment = serializers.CharField(max_length=64, required=False, allow_blank=True)
    status_id = serializers.UUIDField(required=False)
    note = serializers.CharField(required=False, allow_blank=True, max_length=5000)

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("A bug needs a title.")
        return value


class QaOptionSerializer(serializers.ModelSerializer):
    """A severity, priority or label as the settings edit it. The key is made from the first name."""

    class Meta:
        model = QaOption
        fields = ["name", "color", "needs_evidence", "issue_priority"]

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give it a name.")
        return value

    def validate_color(self, value):
        if not HEX_COLOR.match(value):
            raise serializers.ValidationError("A colour is written like #3A7BD5.")
        return value.upper()


class QaTrackerSerializer(serializers.ModelSerializer):
    """A tracker as the workspace settings edit it. The key is made from the first name."""

    class Meta:
        model = QaTracker
        fields = ["name", "prefix", "description", "color", "has_test_cases", "is_helpdesk", "sla"]

    def validate_name(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give the tracker a name.")
        return value

    def validate_prefix(self, value):
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9]{0,7}", value):
            raise serializers.ValidationError("Use 1 to 8 letters or digits, starting with a letter, like SEC.")
        return value

    def validate_sla(self, value):
        """{priority key: {first_response, resolve}} in whole minutes; an empty time means none."""
        if not isinstance(value, dict):
            raise serializers.ValidationError("Send the SLA times by priority.")
        cleaned = {}
        for key, times in value.items():
            if not isinstance(times, dict):
                raise serializers.ValidationError("Send each priority's times as first_response and resolve.")
            row = {}
            for name in ("first_response", "resolve"):
                minutes = times.get(name)
                if minutes in (None, ""):
                    continue
                if not isinstance(minutes, int) or isinstance(minutes, bool) or not 0 < minutes <= 60 * 24 * 90:
                    raise serializers.ValidationError("Times are whole minutes, up to 90 days.")
                row[name] = minutes
            if row:
                cleaned[str(key)[:32]] = row
        return cleaned

    def validate_color(self, value):
        if not HEX_COLOR.match(value):
            raise serializers.ValidationError("A colour is written like #3A7BD5.")
        return value.upper()
