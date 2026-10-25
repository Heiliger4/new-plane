# security.md — Engineering KPI Framework

## Security Requirements & Guidelines

---

## 1. Threat Surface Assessment

This is a **client-side only, in-browser application** with no backend, no server, no database, and no network requests beyond loading static CDN assets. The attack surface is therefore minimal but still requires discipline.

**What exists:**

- Static HTML/CSS/JS files served from the filesystem or a static host
- CDN dependencies loaded over HTTPS (Google Fonts, FontAwesome, KaTeX)
- All data lives in JavaScript memory within the browser tab
- No authentication, no user accounts, no persistent storage

**What does not exist:**

- No backend API
- No database or server-side state
- No cookies, localStorage, or sessionStorage usage
- No user-submitted data sent anywhere
- No authentication tokens

---

## 2. Content Security

### 2.1 No Dynamic HTML Injection from Untrusted Sources

All dynamic HTML rendering in `app.js` uses template literals assigned to `.innerHTML`. This is safe **only because** all data originates from the controlled `appState` object which is initialized from `DEFAULT_STATE` in the source code.

**Rule:** Never render user-typed free-text values directly into `.innerHTML` without sanitization.

**Currently safe inputs** (used only as text content or in known-safe positions):

- Work item titles → rendered as `${wi.title}` inside `<td>` in template literals
- Engineer names → rendered as `${item.name}`
- Teamspace names → rendered as `${ts.name}`

**Risk:** If the app is extended to accept user input that then gets rendered as HTML, XSS becomes possible.

**Mitigation required when extending:** Sanitize all free-text fields before inserting into innerHTML. Use `textContent` for plain text nodes or a sanitizer function:

```javascript
function escapeHTML(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
```

Apply `escapeHTML()` to any value that comes from a user-typed `<input>` or `<textarea>` before placing it in innerHTML.

### 2.2 CDN Dependency Integrity

The app loads external resources from CDNs. These should use Subresource Integrity (SRI) hashes to prevent supply-chain attacks if the CDN is compromised.

**Current CDN dependencies:**

- `https://fonts.googleapis.com` — Google Fonts (CSS only, low risk)
- `https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css`
- `https://cdn.jsdelivr.net/npm/katex@0.16.8/dist/katex.min.css`
- `https://cdn.jsdelivr.net/npm/katex@0.16.8/dist/katex.min.js`

**Recommended:** Add `integrity` and `crossorigin` attributes to all CDN `<link>` and `<script>` tags.

Example:

```html
<link
  rel="stylesheet"
  href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css"
  integrity="sha512-XXXXXX"
  crossorigin="anonymous"
  referrerpolicy="no-referrer"
/>
```

SRI hashes can be generated at: https://www.srihash.org/

### 2.3 No Sensitive Data in Source

The demo data in `DEFAULT_STATE` contains only fictional engineer names (Developer X, Developer Y, Sophia Chen, Marcus Vance, David Miller). No real personal data, credentials, or API keys exist in the codebase.

**Rule:** Never commit real employee data, PII, passwords, or tokens to the source files.

---

## 3. Input Validation

All form inputs must be validated before being added to `appState`.

### 3.1 Required Fields

| Form                | Required Fields                                               |
| ------------------- | ------------------------------------------------------------- |
| Create Work Item    | Title, Teamspace, Assignee, Task Weight, Start Date, End Date |
| Create Teamspace    | Name, KPI Framework                                           |
| Create KPI Template | Name                                                          |
| Add Dimension       | Name, Key, Formula                                            |
| Add Task Weight     | Label, Percentage (1–100), Description                        |
| Team Lead Rating    | At least one rating must be selected before save              |

### 3.2 Numeric Bounds

- Task weight percentage: must be integer between 1 and 100
- Dimension weight: must be integer between 0 and 100; sum of enabled must equal 100
- Bug counts (qaBugs, prodBugs): must be non-negative integers
- Day cost rate: must be a positive number between 0 and 10
- Date fields: start date must not be after end date

### 3.3 Validation Enforcement

Validation is currently done via HTML5 `required`, `min`, `max` attributes plus manual JS checks before pushing to `appState`. The pattern should be:

```javascript
// Before adding to state:
if (!title || title.trim() === '') { showToast('warning', ...); return; }
if (!taskWeightId) { showToast('warning', 'Task Weight is required'); return; }
if (Number(percentage) < 1 || Number(percentage) > 100) { ... return; }
```

---

## 4. Data Integrity Rules

### 4.1 Weight Normalization Invariant

The sum of **enabled** dimension weights must always equal exactly 100 before a version can be enforced. This is both a business rule and a data integrity requirement. The engine enforces it at:

- Enforce button click (hard block if total ≠ 100)
- Auto-redistribute on dimension enable/disable

### 4.2 Version Immutability

Active and Historical versions are treated as immutable. Any edit triggers an automatic branch into a new Draft. This prevents retroactive score manipulation. Never allow direct mutation of a version with status `"active"` or `"historical"`.

### 4.3 Core Template Protection

The `"Development"` role key is the system default. It must never be deletable. Enforce this in the delete handler:

```javascript
if (roleKey === "Development") {
  alert("The Development Team KPI is the core evaluation framework and cannot be deleted.");
  return;
}
```

### 4.4 Minimum Dimension Requirement

At least one dimension must remain enabled at all times. Attempting to disable the last enabled dimension must be blocked:

```javascript
if (currentlyEnabled.length <= 1) {
  showToast('warning', 'Minimum 1 Dimension Required', ...);
  return;
}
```

---

## 5. Deployment Security

If this app is deployed to a web server (not just opened locally), apply these headers:

```http
Content-Security-Policy: default-src 'self';
  style-src 'self' https://fonts.googleapis.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net 'unsafe-inline';
  font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com;
  script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline';
  img-src 'self' data:;
  connect-src 'none';

X-Content-Type-Options: nosniff
X-Frame-Options: SAMEORIGIN
Referrer-Policy: no-referrer
Permissions-Policy: camera=(), microphone=(), geolocation=()
```

Note: `'unsafe-inline'` is required for the inline `<style>` blocks in `kpi_standalone_simulator.html` and for KaTeX rendering. If inline styles are moved to external files, `'unsafe-inline'` can be removed from `style-src`.

---

## 6. Privacy Considerations

- No analytics, tracking pixels, or third-party scripts beyond the CDN assets listed above.
- No user data is transmitted anywhere. All interactions are local to the browser tab.
- If real employee performance data is added (replacing demo data), treat that data as sensitive HR information subject to company data protection policies.
- Do not deploy the app with real employee data on a publicly accessible URL without authentication in front of it.

---

## 7. Future Backend Considerations

If a backend is added in the future, apply these additional controls:

- All API endpoints require authentication (JWT or session-based)
- Rating submissions (team lead ratings) are role-gated — only the designated team lead for a teamspace can submit ratings for its members
- KPI version enforcement is restricted to admin or engineering director roles
- All inputs are validated and sanitized server-side regardless of client-side validation
- Audit log all rating changes and version enforcement events with timestamps and actor identity
- Bug counts sourced from external issue trackers (Jira, Linear) via read-only API tokens — never write-back tokens
