# Plane Hosted (Cloud/Enterprise) vs. Local Self-Hosted (v1.4.2 Community Edition) Feature Checklist

This document details all features present in the **Hosted Plane Cloud (Pro / Enterprise)** environment compared to your **Local Self-Hosted Community Edition (v1.4.2)** codebase (`plane-custom`).

---

## 📋 Master Feature Comparison Checklist

| Feature Category                | Feature Name                          | Hosted Cloud / Enterprise | Local Self-Hosted (v1.4.2) | Status / Notes                                         |
| :------------------------------ | :------------------------------------ | :-----------------------: | :------------------------: | :----------------------------------------------------- |
| **Authentication & SSO**        | Standard Email & Password             |        ✅ Included        |        ✅ Included         | Native Django authentication                           |
|                                 | Google & GitHub OAuth                 |        ✅ Included        |        ✅ Included         | Configurable via OAuth client keys                     |
|                                 | SAML 2.0 & Okta SSO                   |        ✅ Included        |         ❌ Missing         | Enterprise SSO protocol                                |
|                                 | Azure AD / OIDC Sync                  |        ✅ Included        |         ❌ Missing         | Enterprise identity directory sync                     |
|                                 | Enforced Two-Factor (2FA/MFA)         |        ✅ Included        |         ❌ Missing         | Mandatory MFA security policies                        |
| **Permissions & Governance**    | Standard Roles (Admin, Member, Guest) |        ✅ Included        |        ✅ Included         | Workspace and Project member roles                     |
|                                 | Custom Role Builder                   |        ✅ Included        |         ❌ Missing         | Fine-grained permission matrix builder                 |
|                                 | Workspace Audit Logging               |        ✅ Included        |         ❌ Missing         | Complete admin security event trail                    |
|                                 | IP Whitelisting / Geo Restriction     |        ✅ Included        |         ❌ Missing         | Network security boundaries                            |
| **Analytics & Reporting**       | Basic Project & Cycle Analytics       |        ✅ Included        |        ✅ Included         | Status distributions, completed tasks                  |
|                                 | Cross-Workspace Advanced Velocity     |        ✅ Included        |         ❌ Missing         | Multi-workspace throughput reports                     |
|                                 | Custom BI / SQL Query Export          |        ✅ Included        |         ❌ Missing         | Direct data warehouse export pipeline                  |
|                                 | Executive Dashboards                  |        ✅ Included        |         ❌ Missing         | High-level portfolio tracking                          |
| **Time Tracking & Performance** | Native Timer / Stopwatch              |       ❌ Missing\*        |        ❌ Missing\*        | _Not in standard Plane (We are building this custom!)_ |
|                                 | Developer KPI Matrix & Rewards        |       ❌ Missing\*        |        ❌ Missing\*        | _We are building this in `plane-custom`_               |
| **Integrations & Importers**    | Standard GitHub Integration           |        ✅ Included        |        ✅ Included         | Issue linking and PR status sync                       |
|                                 | Webhooks System                       |        ✅ Included        |        ✅ Included         | Outbound HTTP webhooks                                 |
|                                 | Slack & Discord Bot Integration       |        ✅ Included        |         ❌ Limited         | Deep interactive bot integrations                      |
|                                 | Jira / Asana / Linear Importer        |        ✅ Included        |         ⚠️ Partial         | Basic importer present in local CE                     |
|                                 | GitHub Enterprise Server (On-Prem)    |        ✅ Included        |         ❌ Missing         | Custom GitHub Enterprise URLs                          |
| **Branding & Hosting**          | Custom Domain & White-Labeling        |        ✅ Included        |         ❌ Missing         | Removing Plane branding / custom domains               |
|                                 | SLA & Multi-Region High Availability  |        ✅ Included        |         ❌ Missing         | Managed cloud uptime and failover                      |
|                                 | Self-Managed MinIO / S3 Storage       |        ❌ Managed         |        ✅ Included         | Full control over asset storage                        |

---

## 🛠️ Summary of Custom Features Being Built in `plane-custom`

Your local version is currently being augmented with custom features **not available even in Hosted Cloud Plane**:

1. ⏱️ **Automatic & Manual Issue Time Tracking**:
   - Automatic stopwatch timers triggered by workflow state switches (`is_timer_start` / `is_timer_stop`).
   - Lead manual overrides with explicit audit badges.
2. 🏆 **Developer Performance & KPI Scoring Matrix**:
   - Open-ended performance evaluation rules (`TASK_COUNT`, `TASK_TIME_EFFICIENCY`, `LOW_BUG_COUNT`).
   - Configurable percentage salary increase rewards and **Employee of the Month** dashboard widget.
