# QA issue tracker integration for KPI scoring

An implementation guide for the QA team: how to connect the issue tracker to Eaglelion so escaped bugs feed the
**Testing & QA Effectiveness** KPI, and what Eaglelion does with the data.

Everything below is based on the code as it is today:

- `plane/utils/kpi_framework/providers.py`: the HTTP client, caching and fallback.
- `dimensions.py`: the scoring formula.
- `constants.py`: the severity deductions.
- `engine.py`: the monthly calculation.
- `templates.py`: the weights.
- `plane/bgtasks/kpi_framework_task.py` and `plane/celery.py`: the schedule.
- `mocks/issueTracker.json`: the sample data used until the tracker is connected.

Where something is a proposal rather than existing behaviour, it is marked **Proposed**. The companion document
`EXTERNAL_DATA_SOURCES.md` covers all three external systems briefly; this one goes deep on the issue tracker.

---

## 1. Objective

The Development Team KPI scores every engineer each month on six weighted dimensions. One of them, **Testing &
QA Effectiveness (15%)**, measures how many bugs escaped an engineer's work and how severe they were. Eaglelion can't
see those bugs: they are found by QA, support and users, and logged in the issue tracker.

Until the tracker is connected, Eaglelion scores this dimension from bundled sample data and labels the source
"mock". That means 15% of every engineer's score is currently not real.

Integrating the tracker will:

- replace the sample data with real, per-person bug counts for each month
- make the Testing score, the overall KPI score, the leaderboard and Employee of the Month reflect actual quality
- show each person's bugs by severity on their scorecard, so a score can always be explained
- give leadership a monthly count of escaped bugs per engineer, per teamspace and company-wide (the `prod_bugs` figure stored with every score)

## 2. Data source and integration

### What Eaglelion needs from the tracker

For each engineer and each month: **the bugs attributed to that engineer that escaped their work** (found
after the work was handed over by QA, support or users), with each bug's severity.

### Integration approach (already built on Eaglelion's side)

Eaglelion **pulls** from the tracker over HTTPS. Nothing needs to be installed in Eaglelion, and the tracker does not
push anything.

|          |                                                                                                                                                                                        |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Method   | `GET`                                                                                                                                                                                  |
| Path     | `/api/v1/issues/developer/{id}`                                                                                                                                                        |
| `{id}`   | the engineer's **email address as it is in Eaglelion**, URL-encoded (`hana.tesfaye%40eaglelionsystems.com`). Eaglelion falls back to the Eaglelion user id only if the email is empty. |
| Query    | `startDate` and `endDate` as ISO dates, the first and last day of the month being scored (`2026-10-01`, `2026-10-31`)                                                                  |
| Auth     | `Authorization: Bearer <token>`, plus `Accept: application/json`                                                                                                                       |
| Timeout  | 30 seconds per call                                                                                                                                                                    |
| Calls    | one per engineer per calculation. Responses are cached for an hour per engineer and month.                                                                                             |
| Response | `200` with a JSON object whose `issues` key is a list. Anything that isn't a list is treated as a failure.                                                                             |

**What the QA team builds:** a read-only endpoint matching the table above, either in the tracker itself or as a
small adapter in front of it (for example over the Jira or GitLab API). The adapter is also the right place for the
attribution and filtering rules in §3.

### Response format

```json
{
  "issues": [
    {
      "issueId": "BUG-301",
      "developerId": "hana.tesfaye@eaglelionsystems.com",
      "developerName": "Hana Tesfaye",
      "severity": "Major",
      "title": "Wallet API returns 500 on timeout",
      "status": "Closed",
      "createdDate": "2026-10-09T14:22:00Z",
      "reporter": "qa-user-5",
      "workItemId": "NFLX-38"
    }
  ]
}
```

## 3. Data mapping

### Field mapping

| Tracker field                                       | Required    | Used for                 | Maps to in Eaglelion                                                                                                                     |
| --------------------------------------------------- | ----------- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `severity`                                          | **Yes**     | The score                | Counted into `bugs_by_severity` in the Testing dimension (stored in `kpi_score_snapshots.dimensions[].inputs`). Case doesn't matter.     |
| `issueId`                                           | **Yes**     | Identity                 | Not stored today; required so duplicates can be detected (§6).                                                                           |
| `developerId`                                       | Recommended | Checking                 | The engineer's email. Eaglelion already asked for this person, so it is informational, but it lets the adapter's attribution be audited. |
| `createdDate`                                       | Recommended | The period               | Must fall between `startDate` and `endDate`. Eaglelion trusts the endpoint to filter and doesn't re-check it.                            |
| `status`                                            | Optional    | Filtering in the adapter | Not read by Eaglelion (see §6).                                                                                                          |
| `title`, `developerName`, `reporter`, `description` | Optional    | People                   | Ignored by scoring.                                                                                                                      |
| `workItemId`                                        | Optional    | Traceability             | The Eaglelion work item ID (`NFLX-38`). **Proposed:** link the bug to the task on the scorecard.                                         |

### Who a bug belongs to (the people mapping)

Eaglelion identifies people by **email**. Each engineer's email in the tracker, or the adapter's mapping table, must
match their email in Eaglelion exactly (Eaglelion lowercases nothing, so keep tracker emails lowercase). A bug should be
attributed to **the engineer whose change caused it**, not the one who fixed it or the QA engineer who found it.

### Severity mapping

Eaglelion accepts exactly these five values. The adapter must translate the tracker's own priority or severity names
into them; any other value is **silently ignored**, so a bug with an unmapped severity doesn't count at all.

| Eaglelion severity | Deduction | Meaning (`constants.py`)                 | Typical tracker values   |
| ------------------ | --------- | ---------------------------------------- | ------------------------ |
| `Critical`         | 50        | Escaped production crash or blocker      | Blocker, Critical, P0/P1 |
| `Major`            | 35        | Significant feature defect or regression | Major, High, P2          |
| `Minor`            | 20        | Non-blocking UI alignment or edge case   | Minor, Medium, Low, P3   |
| `Feature`          | 5         | Valid scope addition or minor cosmetic   | Improvement, Enhancement |
| `Info`             | 0         | Informational log or clarification       | Trivial, Question, Info  |

The right-hand column is a suggestion for the QA team to confirm (§9).

### Bugs Eaglelion already sees (don't double count)

Separately, Eaglelion counts **bug-labelled work items inside Eaglelion** (labels `bug`, `regression` or `defect`, which are
configurable in Settings > Performance) against the assignee or the parent task's assignee. These are stored as
`lifecycle.qa_bugs` and drive regression penalties on the work item. The tracker's bugs are stored as
`lifecycle.prod_bugs`. **If QA also logs a bug in Eaglelion, the tracker endpoint should not return it**, or the
engineer is penalised twice. Agree on one place per kind of bug: in-sprint QA findings in Eaglelion, escaped bugs in
the tracker.

## 4. KPI requirements

### Implemented: Testing & QA Effectiveness (per engineer, per month)

```
score = max(0, 100 − (50 × Critical + 35 × Major + 20 × Minor + 5 × Feature + 0 × Info))
```

- **Data required:** the engineer's escaped bugs in the month, each with a severity.
- **No bugs:** scores 100 and is marked "no data" on the scorecard. An empty list is a perfect month, not a missing one.
- **Weight:** 15% of the Development Team KPI (`templates.py`). Admins can change the weight per template version.
- **Floor:** two Critical bugs already take the score to 0.
- **Stored:** in `kpi_score_snapshots.dimensions` (score plus `bugs_by_severity` and `deduction`), with `lifecycle.prod_bugs` holding the bug count.
- **Shown in:** each person's KPI scorecard, the leaderboard, the Executive Dashboard and Employee of the Month.

### Reporting that the data enables

These can be computed from what is already stored, with no new data from the tracker:

| Metric                    | Definition                                      | Data                                          |
| ------------------------- | ----------------------------------------------- | --------------------------------------------- |
| Escaped bugs per engineer | Count of tracker bugs in the month              | `lifecycle.prod_bugs`                         |
| Escaped bugs by severity  | Critical, Major, Minor, Feature and Info counts | `dimensions[testing].inputs.bugs_by_severity` |
| Team escaped bugs         | Sum over a teamspace's members                  | snapshots grouped by `team`                   |
| QA trend                  | Month-on-month change in the above              | snapshots across `period_start`               |

### Proposed: metrics for the QA team itself

The **QA & Testing Specialist KPI** template exists in the catalog but has **no dimensions configured yet**. These
are candidate dimensions to agree before any are built. Each needs extra fields from the tracker:

| Metric                | Definition                                                               | Extra data needed                                           |
| --------------------- | ------------------------------------------------------------------------ | ----------------------------------------------------------- |
| Defect detection rate | Bugs found before release ÷ all bugs (found before release plus escaped) | a `foundIn` value per bug, e.g. `QA`, `UAT` or `Production` |
| Defect leakage        | Escaped bugs ÷ all bugs (found before release plus escaped)              | the same                                                    |
| Reopen rate           | Bugs reopened ÷ bugs closed                                              | a `reopenCount` or status history                           |
| Mean time to resolve  | Average of `resolvedDate − createdDate` by severity                      | `resolvedDate`                                              |
| Rejected bug rate     | Bugs closed as invalid or duplicate ÷ bugs reported (QA report quality)  | `resolution` values                                         |

Each would be a new formula in `dimensions.py` plus a source field contract, which follows the same pattern as today.

## 5. Synchronisation

- **When:** Eaglelion recalculates every workspace's KPIs **daily at 00:00 UTC (03:00 Addis Ababa)** for the current month. Anyone with the "Recalculate KPI scores" permission can also start a run from the leaderboard.
- **How:** each run calls the tracker once per engineer for that month. Only one calculation runs per workspace at a time, enforced by a lock.
- **Freshness:** responses are cached for **one hour** per engineer and month, so a manual recalculation straight after a nightly one may reuse the cache. A bug logged today is counted at the latest by the next night's run.
- **History:** every run stores a full snapshot, so past months keep the scores they had. **Proposed:** after a month closes, run one final recalculation on the 1st or 2nd, so late-logged bugs from the last days still count.
- **Consistency:** the tracker is the source of truth for bugs, and Eaglelion never writes to it. To change a past month, fix the data in the tracker and recalculate that month.
- **Status on screen:** each run records the source's status:
  - `live`: the tracker answered
  - `cached`: served from the one-hour cache
  - `mock`: the tracker isn't configured
  - `fallback`: the tracker failed and sample data was used

## 6. Validation and error handling

| Situation                                                              | What Eaglelion does today                                                      | What the QA team should do                                    |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------- |
| Person has no bugs                                                     | `200` with `"issues": []` scores 100 ("no data")                               | Return an empty list, **not 404**                             |
| `401`, `403`, `404`, `5xx`, timeout, invalid JSON, or no `issues` list | Uses **sample data** for that person, logs a warning, marks the run `fallback` | Keep the endpoint available around 00:00 UTC; alert on errors |
| Unknown severity value                                                 | Bug ignored silently                                                           | Map every tracker severity (§3)                               |
| Duplicate bugs (same `issueId` twice)                                  | **Counted twice**                                                              | Return each bug once; deduplicate in the adapter              |
| Bug outside the date window                                            | Counted (Eaglelion trusts the window)                                          | Filter by `createdDate`                                       |
| Invalid, duplicate or won't-fix bugs                                   | Counted, since Eaglelion ignores `status`                                      | Exclude them in the adapter (§9 to confirm)                   |
| Engineer's email differs between systems                               | Tracker returns nothing, so the person scores 100                              | Keep emails identical, or maintain a mapping in the adapter   |
| Non-object entries in the list                                         | Skipped                                                                        | Only return objects                                           |
| More than one page of results                                          | Only the first page is read                                                    | Return the whole month in one response                        |

**Known gaps worth fixing in Eaglelion (proposed, not built):**

1. **Fallback to sample data** keeps the leaderboard filled when the tracker is down, but it scores real people on fake bugs. Once the tracker is live, set `KPI_DATA_SOURCE_MODE` correctly and consider changing the fallback to "keep last known score" or "skip the dimension".
2. **Deduplicate by `issueId`** in `TestingDimension.score`.
3. **Record unknown severities** as a warning on the scorecard instead of dropping them.

## 7. Security and permissions

- **Tracker side:** issue Eaglelion **one read-only token** that can read bugs (and the people mapping) and nothing else. No write, admin or personal-user token.
- **Eaglelion side:** the token and URL live only in the API server's environment file (`apps/api/.env`, git-ignored, readable only by the service user):
  ```
  KPI_ISSUE_TRACKER_URL=https://issues.example.com
  KPI_ISSUE_TRACKER_TOKEN=…
  KPI_DATA_SOURCE_MODE=auto
  ```
  Never put the token in the repository, a ticket, chat or the UI. Eaglelion sends it only to `KPI_ISSUE_TRACKER_URL`, over HTTPS.
- **Rotation:** the token can be rotated by changing the environment file and restarting the API and worker. Agree on an expiry (for example 90 days) and an owner.
- **Data minimisation:** Eaglelion needs severity per engineer. Avoid returning descriptions with customer data. Eaglelion doesn't store the raw records, only the counts.
- **Who sees the results in Eaglelion:**
  - Everyone can see their own scorecard.
  - Seeing others' scores needs "View everyone's KPI scores".
  - Recalculating needs "Recalculate KPI scores".
  - Both permissions are managed in Settings > Roles & permissions.

## 8. Testing and acceptance criteria

### Test scenarios

| #   | Scenario                                        | Expected in Eaglelion                                                                            |
| --- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| 1   | Engineer with no bugs this month                | Testing = 100, "no data"; run source `live`                                                      |
| 2   | One Major and two Minor bugs                    | Testing = 100 − 35 − 40 = **25**; `bugs_by_severity` shows `major: 1, minor: 2`; `prod_bugs = 3` |
| 3   | Two Critical bugs                               | Testing = **0**, never negative                                                                  |
| 4   | Severity sent as `CRITICAL` or `critical`       | Counted as Critical                                                                              |
| 5   | Bug dated last month                            | Not returned by the endpoint and not counted                                                     |
| 6   | Same bug returned twice                         | Counted once (requires adapter deduplication)                                                    |
| 7   | Tracker returns `500` or times out              | Run completes; source shows `fallback`; warning in API logs                                      |
| 8   | Wrong token (`401`)                             | As in scenario 7, and the token is fixed before go-live                                          |
| 9   | Email with `+` or other special characters      | URL-encoded correctly; correct records returned                                                  |
| 10  | Recalculate twice within an hour                | Second run shows `cached` and identical scores                                                   |
| 11  | Bug also logged in Eaglelion with a `bug` label | Counted once overall (agreement in §3)                                                           |

### Acceptance criteria

1. For a sample of at least 5 engineers and one full month, the bug counts by severity in Eaglelion's scorecards **exactly match** a report run in the tracker for the same people and dates.
2. Three consecutive nightly runs show the source as `live` or `cached`, never `mock` or `fallback`.
3. The endpoint answers in under 5 seconds per engineer at the 95th percentile (Eaglelion's limit is 30 seconds).
4. The token can only read bugs: a write attempt with it is refused by the tracker.
5. The token isn't present in the repository, logs or UI.

### How to test without the real tracker

Point `KPI_ISSUE_TRACKER_URL` at a stub server that returns fixed JSON for known emails. Run a recalculation from
the leaderboard, then compare the scorecards. The sample format in `mocks/issueTracker.json` is a ready-made fixture.

## 9. Implementation notes

### Dependencies and configuration

- Python `requests` and Django's cache (Redis) are already used by Eaglelion, so there are no new dependencies on the Eaglelion side.
- The Celery worker and beat must be running for nightly calculations.
- Configuration goes in the three environment variables in §7. `KPI_DATA_SOURCE_MODE=mock` forces sample data, which is useful in staging.
- The Testing dimension must be **enabled** in the active Development Team KPI version (it is by default). Eaglelion only calls the tracker when an enabled dimension needs it.

### Assumptions

- Every engineer being scored has the same email in Eaglelion and in the tracker.
- The tracker can attribute a bug to the engineer whose change caused it.
- Escaped bugs are logged in the tracker, and in-sprint QA findings are logged in Eaglelion, not both.

### Open questions for the QA team

1. Which tracker is it (Jira, GitLab, Azure DevOps, in-house), and who owns the adapter?
2. How is the "caused by" engineer recorded today? Is it a field, a link to the commit or merge request, or a manual tag?
3. What is the exact mapping from the tracker's priorities to the five Eaglelion severities?
4. Which statuses or resolutions should be excluded (duplicate, invalid, won't fix, cannot reproduce)?
5. Should a bug count in the month it was **found** (`createdDate`, today's behaviour) or the month the faulty work was **delivered**?
6. Do we want the proposed QA-team metrics (§4)? If so, which fields (`foundIn`, `resolvedDate`, `reopenCount`, `resolution`) can the tracker provide?
7. Who owns the read-only token, and on what rotation schedule?
8. When the tracker is down, should Eaglelion keep using sample data, keep the last real score, or skip the dimension?
