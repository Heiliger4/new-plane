# KPI external data sources: what we need from other teams

The Development Team KPI scores six dimensions. Three come from Eaglelion itself and need nothing from anyone:

| Dimension                 | Weight | Source                                            |
| ------------------------- | ------ | ------------------------------------------------- |
| Delivery & Productivity   | 20%    | Eaglelion work items (done, on time, task weight) |
| Engineering Quality       | 20%    | Lead's rating in Eaglelion                        |
| Collaboration & Ownership | 15%    | Lead's rating in Eaglelion                        |

The other three need an endpoint from another system:

| Dimension                  | Weight | System                                            | Endpoint                              |
| -------------------------- | ------ | ------------------------------------------------- | ------------------------------------- |
| Testing & QA Effectiveness | 15%    | Issue tracker (QA / support bugs)                 | `GET /api/v1/issues/developer/{id}`   |
| Production Stability       | 20%    | Incident management / monitoring                  | `GET /api/v1/incidents/engineer/{id}` |
| Security & Reliability     | 10%    | Security scanner (SAST / DAST / dependency audit) | `GET /api/v1/security/engineer/{id}`  |

Until an endpoint exists, Eaglelion uses bundled sample data and marks the score as "mock". When an endpoint is down, it falls back to the same sample data and marks it "fallback".

## How Eaglelion calls every endpoint

- **Method:** `GET`, once per person per month being scored. Responses are cached for one hour.
- **`{id}`:** the person's **email address** as it is in Eaglelion (URL-encoded), for example `hana.tesfaye%40eaglelionsystems.com`. If your system uses its own IDs, it needs to accept the email or map it.
- **Query parameters:** `startDate` and `endDate` as ISO dates (`2026-09-01`, `2026-09-30`). Return only records in that window.
- **Auth:** `Authorization: Bearer <token>`. One token per system, read-only.
- **Response:** `200` with a JSON object holding the list under the key shown below. An empty list means "nothing to report" and scores 100. Extra fields are fine; Eaglelion ignores them.
- **Timeout:** Eaglelion waits up to 30 seconds per call.
- **Pagination:** please return the whole window in one response. A person rarely has more than a few dozen records a month.

Configuration on the Eaglelion side, per system (environment variables):

```
KPI_ISSUE_TRACKER_URL=https://issues.example.com
KPI_ISSUE_TRACKER_TOKEN=...
KPI_INCIDENTS_URL=https://incidents.example.com
KPI_INCIDENTS_TOKEN=...
KPI_SECURITY_SCANNER_URL=https://security.example.com
KPI_SECURITY_SCANNER_TOKEN=...
```

## 1. Issue tracker: bugs found in a developer's work

`GET /api/v1/issues/developer/{email}?startDate=2026-09-01&endDate=2026-09-30`

```json
{
  "issues": [
    {
      "issueId": "BUG-301",
      "developerId": "hana.tesfaye@eaglelionsystems.com",
      "severity": "Major",
      "title": "Wallet API returns 500 on timeout",
      "status": "Closed",
      "createdDate": "2026-09-09T14:22:00Z"
    }
  ]
}
```

- **Required:** `issueId` and `severity`.
- **`severity`:** one of `Critical`, `Major`, `Minor`, `Feature`, `Info` (case doesn't matter).
- **Scoring:** 100 minus 50 per Critical, 35 per Major, 20 per Minor, 5 per Feature and 0 per Info, never below 0.
- **Which bugs:** bugs that escaped the developer's work (found by QA, support or users), attributed to the developer who caused them, in the window by `createdDate`.

## 2. Incident management: production incidents caused by a developer's deployed work

`GET /api/v1/incidents/engineer/{email}?startDate=2026-09-01&endDate=2026-09-30`

```json
{
  "incidents": [
    {
      "incidentId": "INC-1001",
      "engineerId": "hana.tesfaye@eaglelionsystems.com",
      "severity": "Major",
      "priority": "P1",
      "title": "Wallet Transfer API high latency",
      "status": "Resolved",
      "detectedDate": "2026-09-10T22:15:00Z",
      "resolvedDate": "2026-09-11T02:45:00Z",
      "workItemId": "NFLX-38"
    }
  ]
}
```

- **Required:** `incidentId` and `severity`.
- **`severity`:** one of `Critical`, `Major`, `Minor`.
- **Scoring:** 100 minus 25 per Critical, 10 per Major and 5 per Minor, never below 0.
- **Which incidents:** incidents attributed to the engineer whose deployed change caused them, not to whoever was on call. Filter by `detectedDate`. `workItemId` (the Eaglelion ID, like `NFLX-38`) is optional but lets us link the incident back to the task.

## 3. Security scanner: scan results for a developer's code

`GET /api/v1/security/engineer/{email}?startDate=2026-09-01&endDate=2026-09-30`

```json
{
  "securityScans": [
    {
      "scanId": "SCAN-5001",
      "engineerId": "hana.tesfaye@eaglelionsystems.com",
      "scanType": "SAST",
      "auditPassRate": 95.0,
      "scanDate": "2026-09-08T10:30:00Z",
      "tool": "SonarQube",
      "totalChecks": 240,
      "passedChecks": 228,
      "failedChecks": 12,
      "workItemId": "NFLX-38"
    }
  ]
}
```

- **Required:** `scanId` and `auditPassRate`.
- **`auditPassRate`:** a number from 0 to 100, the share of checks passed (`passedChecks / totalChecks × 100`).
- **Scoring:** the average `auditPassRate` of the person's scans in the window. No scans scores 100 and is marked "no data".
- **Which scans:** scans of commits or merge requests authored by the person (SAST, DAST, dependency audit), filtered by `scanDate`.

## Errors

- **A person with no records:** return `200` with an empty list, not `404`. An empty list scores 100 and is marked "no data".
- **Any error** (`401`/`403`/`404`/`5xx`, a timeout, invalid JSON or a missing list key): Eaglelion falls back to sample data for that person and month, logs a warning, and the leaderboard marks the source "fallback".

## Quick checklist for each team

1. Expose the `GET` endpoint above, keyed by email, filtered by `startDate`/`endDate`.
2. Return the list under the exact key: `issues`, `incidents` or `securityScans`.
3. Include the required fields with the allowed values.
4. Give us the base URL and a read-only bearer token.
