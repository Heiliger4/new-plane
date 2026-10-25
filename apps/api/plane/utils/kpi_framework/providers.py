"""
External data sources for the API-driven dimensions. Each provider calls its system with a bearer
token, caches responses for an hour, and falls back to the bundled mock JSON when the system is not
configured (development) or does not answer. Providers are registered by data source key.

Configuration (environment):
  KPI_<SOURCE>_URL     base URL, e.g. https://issues.example.com
  KPI_<SOURCE>_TOKEN   bearer token
  KPI_DATA_SOURCE_MODE "auto" (default) or "mock" to always use the mock files
"""

# Python imports
import json
import logging
import os
from pathlib import Path
from urllib.parse import quote

# Third party imports
import requests

# Django imports
from django.core.cache import cache

# Module imports
from .dimensions import DataSource

logger = logging.getLogger("plane.kpi")

MOCK_DIR = Path(__file__).resolve().parent / "mocks"
CACHE_SECONDS = 60 * 60
REQUEST_TIMEOUT_SECONDS = 30


class SourceStatus:
    LIVE = "live"  # answered by the configured system
    CACHED = "cached"  # served from the one-hour cache
    MOCK = "mock"  # no system configured, mock data in use
    FALLBACK = "fallback"  # the system failed, mock data in use


class ExternalDataProvider:
    source = ""
    label = ""
    env_prefix = ""
    path_template = ""
    records_key = ""
    owner_key = ""
    mock_file = ""

    @property
    def base_url(self):
        return os.environ.get(f"KPI_{self.env_prefix}_URL", "").rstrip("/")

    @property
    def token(self):
        return os.environ.get(f"KPI_{self.env_prefix}_TOKEN", "")

    @property
    def is_configured(self):
        return bool(self.base_url) and os.environ.get("KPI_DATA_SOURCE_MODE", "auto") != "mock"

    def describe(self):
        return {
            "source": self.source,
            "label": self.label,
            "endpoint": self.path_template,
            "is_configured": self.is_configured,
        }

    # mock data

    def mock_records(self):
        try:
            with open(MOCK_DIR / self.mock_file, encoding="utf-8") as handle:
                records = json.load(handle).get(self.records_key, [])
        except (OSError, ValueError):
            logger.warning("KPI mock file %s could not be read", self.mock_file)
            return []
        return [record for record in records if isinstance(record, dict)]

    def mock_records_for(self, member):
        """
        Mock records belong to sample people (eng-1, eng-2, ...). A member whose id, email or name
        matches a sample owner gets that person's records; anyone else is mapped onto one sample
        owner deterministically, so development data stays stable between runs.
        """
        records = self.mock_records()
        owners = sorted({str(record.get(self.owner_key)) for record in records if record.get(self.owner_key)})
        if not owners:
            return []
        identities = {
            str(member["id"]),
            (member.get("email") or "").lower(),
            (member.get("display_name") or "").lower(),
        }
        owner = next((owner for owner in owners if owner.lower() in identities), None)
        if owner is None:
            owner = owners[int(str(member["id"]).replace("-", ""), 16) % len(owners)]
        return [record for record in records if str(record.get(self.owner_key)) == owner]

    # live data

    def external_id(self, member):
        return member.get("email") or str(member["id"])

    def fetch_live(self, member, period_start, period_end):
        url = self.base_url + self.path_template.format(id=quote(self.external_id(member), safe=""))
        response = requests.get(
            url,
            params={"startDate": period_start.isoformat(), "endDate": period_end.isoformat()},
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        records = response.json().get(self.records_key)
        if not isinstance(records, list):
            raise ValueError(f"{self.label} returned no '{self.records_key}' list")
        return [record for record in records if isinstance(record, dict)]

    def fetch(self, member, period_start, period_end):
        """(records, status) for one member and period."""
        if not self.is_configured:
            return self.mock_records_for(member), SourceStatus.MOCK

        cache_key = f"kpi:{self.source}:{self.external_id(member)}:{period_start}:{period_end}"
        try:
            cached = cache.get(cache_key)
        except Exception:
            cached = None
        if cached is not None:
            return cached, SourceStatus.CACHED

        try:
            records = self.fetch_live(member, period_start, period_end)
        except Exception as error:
            logger.warning("%s unavailable, using mock data: %s", self.label, error)
            return self.mock_records_for(member), SourceStatus.FALLBACK

        try:
            cache.set(cache_key, records, CACHE_SECONDS)
        except Exception:
            pass
        return records, SourceStatus.LIVE


PROVIDER_REGISTRY = {}


def register_provider(cls):
    instance = cls()
    PROVIDER_REGISTRY[instance.source] = instance
    return cls


def get_provider(source):
    return PROVIDER_REGISTRY.get(source)


@register_provider
class IssueTrackerProvider(ExternalDataProvider):
    source = DataSource.ISSUE_TRACKER
    label = "Issue Tracker API"
    env_prefix = "ISSUE_TRACKER"
    path_template = "/api/v1/issues/developer/{id}"
    records_key = "issues"
    owner_key = "developerId"
    mock_file = "issueTracker.json"


@register_provider
class IncidentManagementProvider(ExternalDataProvider):
    source = DataSource.INCIDENT_MANAGEMENT
    label = "Incident Management API"
    env_prefix = "INCIDENTS"
    path_template = "/api/v1/incidents/engineer/{id}"
    records_key = "incidents"
    owner_key = "engineerId"
    mock_file = "productionStability.json"


@register_provider
class SecurityScannerProvider(ExternalDataProvider):
    source = DataSource.SECURITY_SCANNER
    label = "Security Scanner API"
    env_prefix = "SECURITY_SCANNER"
    path_template = "/api/v1/security/engineer/{id}"
    records_key = "securityScans"
    owner_key = "engineerId"
    mock_file = "securityReliability.json"
