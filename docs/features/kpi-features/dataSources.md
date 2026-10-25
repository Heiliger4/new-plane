# dataSources.md — KPI Framework Data Sources

## External API Integrations & Mock Data Specifications

---

## Overview

The KPI Framework integrates with **3 external APIs** to calculate performance scores. During development and when APIs are unavailable, the system falls back to mock JSON files stored in the `/mocks` folder.

---

## Data Source Mapping by Dimension

| Dimension                     | Data Source                 | Type                             | Mock File                  | Required API Endpoint                 |
| ----------------------------- | --------------------------- | -------------------------------- | -------------------------- | ------------------------------------- |
| 1. Delivery & Predictability  | Work Items Module           | Internal                         | N/A                        | Existing system                       |
| 2. Engineering Quality        | Team Lead / Director Rating | Internal (Manual, every 15 days) | N/A                        | Stored in database                    |
| 3. Testing & QA Effectiveness | Issue Tracker API           | **External API**                 | `issueTracker.json`        | `GET /api/v1/issues/developer/{id}`   |
| 4. Production Stability       | Incident Management API     | **External API**                 | `productionStability.json` | `GET /api/v1/incidents/engineer/{id}` |
| 5. Security & Reliability     | Security Scanner API        | **External API**                 | `securityReliability.json` | `GET /api/v1/security/engineer/{id}`  |
| 6. Collaboration & Ownership  | Team Lead / Director Rating | Internal (Manual, every 15 days) | N/A                        | Stored in database                    |

---

## 1. Issue Tracker API (Testing & QA Effectiveness)

### Purpose

Fetches all bugs associated with a developer to calculate escaped bug severity deductions. **Evaluation is based solely on severity.**

### API Specification

**Endpoint:** `GET /api/v1/issues/developer/{developerId}`

**Authentication:** Bearer token in `Authorization` header

**Query Parameters:**

- `startDate` (optional): ISO date, e.g., `2026-09-01`
- `endDate` (optional): ISO date, e.g., `2026-10-01`
- `severity` (optional): Filter by severity, e.g., `Critical,Major`

**Rate Limit:** 100 requests/minute per API key

**Important Note:** This external platform has NO knowledge of your work items or internal project structure. Bugs are attached to developers directly.

### Required Response Fields

```json
{
  "issues": [
    {
      "issueId": "BUG-301", // REQUIRED: Unique bug identifier
      "developerId": "eng-1", // REQUIRED: Developer who owns this bug
      "developerName": "Alice Chen", // REQUIRED: Developer's display name
      "severity": "Major", // REQUIRED: Critical|Major|Minor|Feature|Info
      "title": "Bug description", // INFORMATIONAL ONLY
      "status": "Closed", // INFORMATIONAL ONLY
      "createdDate": "2026-09-09T14:22:00Z", // INFORMATIONAL ONLY
      "reporter": "qa-user-5", // INFORMATIONAL ONLY
      "assignee": "eng-1", // INFORMATIONAL ONLY
      "description": "..." // INFORMATIONAL ONLY
    }
  ]
}
```

**Evaluation Metric:** `severity` field only

### Calculation Formula

```
dimTesting = max(0, 100% - Σ(N_severity × D_severity%))

Where:
- N_severity = count of bugs at each severity level
- D_severity = deduction percentage per severity (Critical: 50%, Major: 35%, Minor: 20%, Feature: 5%, Info: 0%)
```

### Mock File

**Location:** `/mocks/issueTracker.json`

Contains sample bug data for developers eng-1, eng-2, eng-3 with various severities.

**How to use in code:**

```javascript
async function fetchIssues(developerId) {
  try {
    const response = await fetch(`/api/v1/issues/developer/${developerId}`, {
      headers: { Authorization: `Bearer ${apiToken}` },
    });
    return await response.json();
  } catch (error) {
    console.warn("Issue Tracker API unavailable, using mock data");
    const mockData = await fetch("/mocks/issueTracker.json");
    const data = await mockData.json();
    return { issues: data.issues.filter((i) => i.developerId === developerId) };
  }
}
```

---

## 2. Incident Management API (Production Stability)

### Purpose

Fetches production incidents attributed to an engineer. **Evaluation is based solely on severity.**

### API Specification

**Endpoint:** `GET /api/v1/incidents/engineer/{engineerId}`

**Authentication:** Bearer token in `Authorization` header

**Query Parameters:**

- `startDate` (optional): ISO date
- `endDate` (optional): ISO date
- `severity` (optional): Filter by severity, e.g., `Critical,Major`

**Rate Limit:** 50 requests/minute per API key

**Important Note:** This external platform has NO knowledge of your work items or internal project structure. Incidents are attached to engineers directly.

### Required Response Fields

```json
{
  "incidents": [
    {
      "incidentId": "INC-1001", // REQUIRED: Unique incident identifier
      "engineerId": "eng-1", // REQUIRED: Engineer responsible
      "engineerName": "Alice Chen", // REQUIRED: Engineer's display name
      "severity": "Major", // REQUIRED: Critical|Major|Minor
      "title": "Wallet Transfer API High Latency", // INFORMATIONAL ONLY
      "priority": "P1", // INFORMATIONAL ONLY
      "status": "Resolved", // INFORMATIONAL ONLY
      "detectedDate": "2026-09-10T22:15:00Z", // INFORMATIONAL ONLY
      "resolvedDate": "2026-09-11T02:45:00Z", // INFORMATIONAL ONLY
      "mttr": 270, // INFORMATIONAL ONLY
      "impactedUsers": 1250, // INFORMATIONAL ONLY
      "rootCause": "...", // INFORMATIONAL ONLY
      "workItemId": "wi-101", // INFORMATIONAL ONLY
      "assignee": "eng-1", // INFORMATIONAL ONLY
      "oncallEngineer": "eng-1" // INFORMATIONAL ONLY
    }
  ]
}
```

**Evaluation Metric:** `severity` field only

### Calculation Formula

```
dimStability = max(0, 100 - (N_Critical × 25) - (N_Major × 10) - (N_Minor × 5))

Where:
- N_Critical = count of Critical severity incidents
- N_Major = count of Major severity incidents
- N_Minor = count of Minor severity incidents
- Observation window = 14 days rolling from task completion date
```

### Mock File

**Location:** `/mocks/productionStability.json`

Contains sample incident data for engineers with various severity levels.

**How to use in code:**

```javascript
async function fetchIncidents(engineerId, observationWindowStart, observationWindowEnd) {
  try {
    const response = await fetch(
      `/api/v1/incidents/engineer/${engineerId}?startDate=${observationWindowStart}&endDate=${observationWindowEnd}`,
      { headers: { Authorization: `Bearer ${apiToken}` } }
    );
    return await response.json();
  } catch (error) {
    console.warn("Incident API unavailable, using mock data");
    const mockData = await fetch("/mocks/productionStability.json");
    const data = await mockData.json();
    return { incidents: data.incidents.filter((i) => i.engineerId === engineerId) };
  }
}
```

---

## 3. Security Scanner API (Security & Reliability)

### Purpose

Fetches security audit results for an engineer's code. **Evaluation is based solely on auditPassRate.**

### API Specification

**Endpoint:** `GET /api/v1/security/engineer/{engineerId}`

**Authentication:** Bearer token in `Authorization` header

**Query Parameters:**

- `startDate` (optional): ISO date
- `endDate` (optional): ISO date
- `scanType` (optional): Filter by type, e.g., `SAST,DAST`

**Rate Limit:** 50 requests/minute per API key

**Important Note:** This external platform has NO knowledge of your work items or internal project structure. Scans are attached to engineers directly.

### Required Response Fields

```json
{
  "securityScans": [
    {
      "scanId": "SCAN-5001",                    // REQUIRED: Unique scan identifier
      "engineerId": "eng-1",                     // REQUIRED: Engineer being scanned
      "engineerName": "Alice Chen",              // REQUIRED: Engineer's display name
      "auditPassRate": 95.0,                     // REQUIRED: Percentage (0-100) - PRIMARY EVALUATION METRIC
      "scanType": "SAST",                        // INFORMATIONAL ONLY
      "scanDate": "2026-09-08T10:30:00Z",       // INFORMATIONAL ONLY
      "tool": "SonarQube",                       // INFORMATIONAL ONLY
      "totalChecks": 240,                        // INFORMATIONAL ONLY
      "passedChecks": 228,                       // INFORMATIONAL ONLY
      "failedChecks": 12,                        // INFORMATIONAL ONLY
      "workItemId": "wi-101",                    // INFORMATIONAL ONLY
      "vulnerabilities": [...]                   // INFORMATIONAL ONLY
    }
  ]
}
```

**Evaluation Metric:** `auditPassRate` field only

### Calculation Formula

```
dimSecurity = avgAuditPassRate%

Where:
- avgAuditPassRate = average auditPassRate across all scans for the engineer
```

### Mock File

**Location:** `/mocks/securityReliability.json`

Contains sample security scan data including SAST, DAST, and dependency audit results.

**How to use in code:**

```javascript
async function fetchSecurityScans(engineerId) {
  try {
    const response = await fetch(`/api/v1/security/engineer/${engineerId}`, {
      headers: { Authorization: `Bearer ${apiToken}` },
    });
    return await response.json();
  } catch (error) {
    console.warn("Security API unavailable, using mock data");
    const mockData = await fetch("/mocks/securityReliability.json");
    const data = await mockData.json();
    return { securityScans: data.securityScans.filter((s) => s.engineerId === engineerId) };
  }
}
```

---

## API Integration Architecture

### Request Flow

```
User opens KPI Dashboard
    ↓
System calls calculateEngineerScores(engineerId)
    ↓
    ├─ Dimension 1 (Delivery): Read from Work Items DB ✓
    ├─ Dimension 2 (Quality): Read from Engineer.ratings.quality ✓
    ├─ Dimension 3 (Testing): → API Call → fetchIssues(engineerId)
    │                             ↓ (if fail) → fallback to mocks/issueTracker.json
    ├─ Dimension 4 (Stability): → API Call → fetchIncidents(engineerId)
    │                             ↓ (if fail) → fallback to mocks/productionStability.json
    ├─ Dimension 5 (Security): → API Call → fetchSecurityScans(engineerId)
    │                             ↓ (if fail) → fallback to mocks/securityReliability.json
    └─ Dimension 6 (Collab): Read from Engineer.ratings.collab ✓
    ↓
Return aggregated KPI score
```

### Error Handling

**Network Failure:**

```javascript
try {
  const data = await fetchFromAPI(endpoint);
  return data;
} catch (error) {
  console.warn("API unavailable, using mock data:", error.message);
  showToast("warning", "API Unavailable", "Using cached/mock data for this dimension");
  return await fetchMockData(mockFilePath);
}
```

**API Rate Limiting:**

```javascript
if (response.status === 429) {
  const retryAfter = response.headers.get("Retry-After") || 60;
  console.warn(`Rate limited. Retry after ${retryAfter}s`);
  showToast("warning", "Rate Limited", `Please wait ${retryAfter}s before refreshing`);
  // Use cached data if available
  return getCachedData(cacheKey) || (await fetchMockData(mockFilePath));
}
```

**Invalid Response:**

```javascript
const data = await response.json();
if (!data.issues || !Array.isArray(data.issues)) {
  throw new Error("Invalid API response format");
}
```

### Caching Strategy

Cache API responses for **1 hour** to reduce load:

```javascript
const CACHE_DURATION = 60 * 60 * 1000; // 1 hour in ms

async function fetchWithCache(endpoint, cacheKey) {
  const cached = localStorage.getItem(cacheKey);
  if (cached) {
    const { data, timestamp } = JSON.parse(cached);
    if (Date.now() - timestamp < CACHE_DURATION) {
      console.log("Using cached data for", endpoint);
      return data;
    }
  }

  const data = await fetchFromAPI(endpoint);
  localStorage.setItem(
    cacheKey,
    JSON.stringify({
      data,
      timestamp: Date.now(),
    })
  );
  return data;
}
```

### API Connection Status Indicator

Show API status in Performance Config tab:

```html
<div class="api-status-panel">
  <div class="api-status-item">
    <span class="status-dot" id="issue-tracker-status"></span>
    Issue Tracker API: <span id="issue-tracker-label">Connected</span>
  </div>
  <div class="api-status-item">
    <span class="status-dot" id="incident-api-status"></span>
    Incident Management API: <span id="incident-api-label">Connected</span>
  </div>
  <div class="api-status-item">
    <span class="status-dot" id="security-api-status"></span>
    Security Scanner API: <span id="security-api-label">Connected</span>
  </div>
</div>
```

**Status Indicators:**

- Green dot: API connected, real data
- Yellow dot: API unavailable, using cached data
- Red dot: API failed, using mock data

---

## Development Mode

During development, set `DEV_MODE = true` to always use mock files:

```javascript
const DEV_MODE = true; // Set to false in production

async function fetchIssues(engineerId) {
  if (DEV_MODE) {
    console.log("[DEV MODE] Using mock Issue Tracker data");
    return await fetchMockData("/mocks/issueTracker.json", engineerId);
  }
  // ... normal API call
}
```

---

## Summary

- **3 external APIs** are required for full KPI calculation
- **3 mock JSON files** provide fallback data during development or API outages
- **Automatic fallback** to mocks when APIs fail
- **1-hour caching** reduces API load
- **Status indicators** show which APIs are active
- **Dev mode** forces mock data for local development without backend dependencies
