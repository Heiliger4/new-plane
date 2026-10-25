"""
Static dataset for `manage.py seed_eaglelion`.

Every record has a stable natural key (email, slug, identifier, name or
`key`) so the command can look it up before creating it. Dates are offsets in
days from the Monday of the week the seed first runs.
"""

ORGANIZATION_NAME = "Eaglelion System Groups"
EMAIL_DOMAIN = "eaglelionsystems.com"
SEED_SOURCE = "eaglelion_seed"

# (first name, last name, job title, workspace role)
USERS = [
    ("Kidus", "Paulos", "Engineering Director", 20),
    ("Abel", "Gebremariam", "Engineering Manager", 20),
    ("Liya", "Kebede", "Product Manager", 20),
    ("Hana", "Tesfaye", "Senior Backend Engineer", 15),
    ("Henok", "Ayele", "Staff Engineer, Streaming", 15),
    ("Samuel", "Bekele", "Backend Engineer, Payments", 15),
    ("Mikiyas", "Assefa", "Security Engineer", 15),
    ("Bethlehem", "Getachew", "Senior Frontend Engineer", 15),
    ("Eyerusalem", "Tilahun", "Frontend Engineer", 15),
    ("Yonatan", "Girma", "Mobile Lead (iOS)", 15),
    ("Biniyam", "Desta", "Android Engineer", 15),
    ("Natnael", "Mekonnen", "Machine Learning Engineer", 15),
    ("Mahlet", "Gebreyes", "Data Scientist", 15),
    ("Selam", "Worku", "Data Engineer", 15),
    ("Dawit", "Alemu", "Site Reliability Engineer", 15),
    ("Meron", "Haile", "Product Designer", 15),
    ("Ruth", "Tadesse", "QA Lead", 15),
    ("Tsion", "Mulugeta", "QA Engineer", 15),
]

OWNER = "kidus"
NETFLIX_LEAD = "abel"


def user_key(first_name):
    return first_name.lower()


def user_email(first_name, last_name):
    return f"{first_name}{last_name}@{EMAIL_DOMAIN}".lower()


WORKSPACES = [
    {"name": "Eaglelion System Technology", "slug": "eaglelion-system-technology", "organization_size": "51-200"},
    {"name": "Starpay", "slug": "starpay", "organization_size": "11-50"},
    {"name": "Choice", "slug": "choice", "organization_size": "11-50"},
    {"name": "TechB Computer Security", "slug": "techb-computer-security", "organization_size": "11-50"},
]
PROJECT_WORKSPACE = "eaglelion-system-technology"

NETFLIX = {
    "name": "Netflix",
    "identifier": "NFLX",
    "description": (
        "Engineering workstream for the Netflix streaming platform: identity, playback, discovery, "
        "billing and the client apps that sit on top of them."
    ),
    "logo_props": {"in_use": "emoji", "emoji": {"value": "127916"}},
}
# Created with nothing but what the app itself creates for a new project.
EMPTY_PROJECTS = [
    {"name": "Rouge AI", "identifier": "ROUGE", "description": "Generative AI assistant for retail merchandising."},
    {"name": "Cluely AI", "identifier": "CLUELY", "description": "Real-time meeting copilot and note taker."},
]

# Netflix project roles; everyone else in the workspace is not a project member.
NETFLIX_ADMINS = ["kidus", "abel", "liya"]
NETFLIX_MEMBERS = [
    "hana", "henok", "samuel", "mikiyas", "bethlehem", "eyerusalem", "yonatan", "biniyam",
    "natnael", "mahlet", "selam", "dawit", "meron", "ruth", "tsion",
]  # fmt: skip

# Extra workflow state on top of the app's defaults (Backlog, Todo, In Progress, Done, Cancelled, Triage)
EXTRA_STATES = [{"name": "In Review", "color": "#8B5CF6", "group": "started", "sequence": 37500}]

LABELS = [
    # name, color, description
    ("bug", "#EF4444", "Something is broken in production or staging"),
    ("feature", "#3B82F6", "New user-facing capability"),
    ("tech-debt", "#A855F7", "Refactoring and cleanup with no user-facing change"),
    ("performance", "#F59E0B", "Latency, throughput or resource usage"),
    ("security", "#DC2626", "Security hardening and vulnerability fixes"),
    ("ux", "#EC4899", "Design and usability improvements"),
    ("backend", "#0EA5E9", "Services and APIs"),
    ("frontend", "#14B8A6", "Web client"),
    ("mobile", "#22C55E", "iOS and Android clients"),
    ("infra", "#64748B", "Infrastructure, CI/CD and observability"),
    ("data", "#6366F1", "Pipelines, analytics and ML features"),
]

WORK_ITEM_TYPES = [
    # name, description, is_default
    ("Task", "A unit of engineering work", True),
    ("Story", "A user-facing capability broken into tasks", False),
    ("Bug", "A defect that needs fixing", False),
    ("Spike", "Time-boxed research to reduce uncertainty", False),
]

ESTIMATE = {"name": "Story points", "type": "points", "points": ["1", "2", "3", "5", "8", "13"]}

# Workspace-wide teamspaces (the standard set): every person belongs to one.
GLOBAL_TEAMS = {
    "Frontend": ["bethlehem", "eyerusalem", "yonatan", "biniyam", "meron"],
    "Backend": ["hana", "henok", "samuel", "natnael"],
    "Infra": ["dawit", "mikiyas"],
    "DBA": ["selam", "mahlet"],
    "Scrum": ["kidus", "abel", "liya", "ruth", "tsion"],
}

# The global teamspaces Netflix enables: global team, lead, members (all from that global team)
TEAMSPACES = [
    ("Frontend", "yonatan", ["yonatan", "bethlehem", "eyerusalem", "biniyam", "meron"]),
    ("Backend", "hana", ["hana", "henok", "samuel", "natnael"]),
    ("Infra", "dawit", ["dawit", "mikiyas"]),
    ("DBA", "selam", ["selam", "mahlet"]),
    ("Scrum", "ruth", ["ruth", "tsion", "liya"]),
]

# Teamspaces from earlier versions of this seed, replaced by the standard ones above
LEGACY_TEAMSPACES = [
    "Streaming Platform",
    "Growth & Discovery",
    "Client Apps",
    "Payments & Identity",
    "Quality Engineering",
]

# key, name, lead, members, status, start offset, target offset, description
MODULES = [
    ("auth", "Authentication & Identity", "mikiyas", ["mikiyas", "samuel", "hana"], "in-progress", -42, 13,
     "Sign-in, OAuth providers, sessions and device management."),
    ("profiles", "User Profiles", "eyerusalem", ["eyerusalem", "bethlehem", "hana"], "in-progress", -28, 27,
     "Household profiles, avatars, maturity settings and preferences."),
    ("streaming", "Video Streaming", "henok", ["henok", "hana", "dawit"], "in-progress", -42, 27,
     "Playback service, adaptive bitrate, DRM and startup latency."),
    ("discovery", "Content Discovery", "bethlehem", ["bethlehem", "natnael", "selam"], "in-progress", -28, 13,
     "Search, browse rows and title detail pages."),
    ("recs", "Recommendations", "natnael", ["natnael", "mahlet", "selam"], "in-progress", -42, 27,
     "Ranking models, candidate generation and experimentation."),
    ("billing", "Subscriptions & Payments", "samuel", ["samuel", "mikiyas"], "in-progress", -28, 27,
     "Plans, renewals, payment methods and dunning."),
    ("notifications", "Notifications", "hana", ["hana", "yonatan", "biniyam"], "planned", 0, 27,
     "Push, email and in-app notifications with user preferences."),
    ("mobile", "Mobile Experience", "yonatan", ["yonatan", "biniyam", "meron"], "in-progress", -42, 27,
     "iOS and Android apps, downloads and offline playback."),
    ("web", "Web Experience", "bethlehem", ["bethlehem", "eyerusalem", "meron"], "completed", -42, -1,
     "Web player, TV-style navigation and accessibility."),
    ("infra", "Infrastructure", "dawit", ["dawit", "henok", "selam"], "in-progress", -42, 27,
     "Kubernetes platform, CI/CD, observability and cost."),
]  # fmt: skip

# key, name, start offset, end offset (inclusive), description
CYCLES = [
    ("s21", "Sprint 21", -42, -29, "Hardening the playback pipeline ahead of the summer catalogue launch."),
    ("s22", "Sprint 22", -28, -15, "Identity migration and recommendation model refresh."),
    ("s23", "Sprint 23", -14, -1, "Billing reliability and web player accessibility."),
    ("s24", "Sprint 24", 0, 13, "Startup latency, parental controls and notification preferences."),
    ("s25", "Sprint 25", 14, 27, "Offline downloads and search relevance."),
]

# Work items. Fields:
#   key, title, module, type, state, priority, points, assignees, labels, cycle,
#   start offset, due offset, parent key, context, acceptance criteria
WORK_ITEMS = [
    # --- Authentication & Identity
    ("auth-epic", "Migrate sign-in to the new identity service", "auth", "Story", "In Progress", "high", "13",
     ["mikiyas"], ["security", "backend"], "s24", -42, 13, None,
     "The legacy session service is being retired. All clients must authenticate through the new identity "
     "service with short-lived access tokens and rotating refresh tokens.",
     ["All clients use the identity service for sign-in", "Legacy session tables are read-only",
      "Rollback plan documented and rehearsed"]),
    ("auth-oauth", "Implement OAuth login flow with Google and Apple", "auth", "Task", "Done", "high", "8",
     ["mikiyas", "samuel"], ["feature", "security", "backend"], "s22", -28, -16, "auth-epic",
     "Members ask to sign in without a password. Add Google and Apple as OAuth providers using PKCE.",
     ["PKCE enforced for every provider", "Existing accounts are linked by verified email",
      "Provider errors map to friendly messages"]),
    ("auth-refresh", "Rotate refresh tokens on every use", "auth", "Task", "In Review", "urgent", "5",
     ["mikiyas"], ["security", "backend"], "s24", -3, 6, "auth-epic",
     "Refresh tokens are currently long lived. Rotate them on use and detect reuse of an old token.",
     ["Reuse of a rotated token revokes the whole family", "Token lifetime configurable per client"]),
    ("auth-devices", "Show signed-in devices and allow remote sign-out", "auth", "Story", "Todo", "medium", "5",
     ["hana", "eyerusalem"], ["feature", "frontend", "backend"], "s25", 14, 27, "auth-epic",
     "Members want to see where they are signed in and sign out of a lost device.",
     ["Device list shows name, location and last activity", "Remote sign-out takes effect within 60 seconds"]),
    ("auth-rate-limit", "Rate limit password sign-in attempts per account", "auth", "Bug", "Done", "urgent", "3",
     ["mikiyas"], ["bug", "security"], "s23", -14, -9, None,
     "Credential-stuffing traffic was observed against the sign-in endpoint with no per-account limit.",
     ["Max 5 failed attempts per account per 15 minutes", "Lockout events reach the security dashboard"]),

    # --- User Profiles
    ("prof-parental", "Add parental controls with PIN-protected profiles", "profiles", "Story", "In Progress",
     "high", "8", ["eyerusalem", "hana"], ["feature", "frontend", "backend"], "s24", 0, 12, None,
     "Parents need to restrict titles by maturity rating and lock adult profiles behind a PIN.",
     ["Maturity rating filter applied to every browse and search surface", "PIN required to open locked profiles",
      "PIN reset requires account password"]),
    ("prof-avatars", "Redesign profile avatar picker", "profiles", "Task", "Done", "low", "3",
     ["meron", "eyerusalem"], ["ux", "frontend"], "s22", -26, -18, None,
     "The avatar picker is a flat grid of 120 images with no grouping. Group avatars by franchise.",
     ["Avatars grouped by franchise", "Keyboard and remote navigation supported"]),
    ("prof-watch-sync", "Implement watch-history synchronization across devices", "profiles", "Task", "In Review",
     "high", "8", ["hana"], ["backend", "data"], "s24", -2, 9, None,
     "Resume points diverge when a member switches devices mid-episode. Sync watch history through an "
     "event stream with last-writer-wins per title.",
     ["Resume point available on another device within 5 seconds", "Conflicts resolved by latest event time",
      "Backfill job for existing history"]),
    ("prof-language", "Persist audio and subtitle language per profile", "profiles", "Task", "Todo", "medium", "2",
     ["eyerusalem"], ["feature", "frontend"], "s24", 2, 11, None,
     "Language choices reset to defaults on every title. Store the last choice per profile.",
     ["Choice persisted per profile", "Falls back to title default when unavailable"]),

    # --- Video Streaming
    ("stream-abr", "Add adaptive bitrate streaming for 4K HDR titles", "streaming", "Story", "In Progress", "high",
     "13", ["henok", "dawit"], ["feature", "performance", "backend"], "s24", -14, 13, None,
     "4K HDR titles are served at a fixed bitrate, causing rebuffering on congested networks.",
     ["ABR ladder generated for every 4K HDR title", "Rebuffer ratio below 0.4% in canary",
      "Bitrate switches logged for QoE analysis"]),
    ("stream-ladder", "Generate per-title encoding ladders", "streaming", "Task", "Done", "high", "8", ["henok"],
     ["backend", "performance"], "s23", -14, -3, "stream-abr",
     "Use complexity analysis to pick resolution and bitrate pairs per title instead of a fixed ladder.",
     ["Ladder stored with the title manifest", "Average bitrate reduced by at least 15% at equal VMAF"]),
    ("stream-startup", "Optimize video startup latency", "streaming", "Task", "In Progress", "urgent", "8",
     ["henok", "hana"], ["performance", "backend"], "s24", 0, 10, "stream-abr",
     "p95 time-to-first-frame is 2.8s on mobile networks. Target is under 1.5s.",
     ["Prefetch manifest and first segment on hover", "License request issued in parallel with manifest",
      "p95 time-to-first-frame under 1.5s in canary"]),
    ("stream-drm", "Renew Widevine licenses before expiry during long sessions", "streaming", "Bug", "Done",
     "urgent", "5", ["henok"], ["bug", "security"], "s22", -27, -22, None,
     "Playback stops after six hours on Android TV because the license is not renewed.",
     ["License renewed 10 minutes before expiry", "No playback interruption in an 8 hour soak test"]),
    ("stream-cdn-failover", "Fail over to the secondary CDN on edge errors", "streaming", "Task", "Todo", "high",
     "5", ["dawit", "henok"], ["infra", "performance"], "s25", 14, 25, "stream-abr",
     "Edge 5xx bursts currently end the session. The player should switch CDN without user action.",
     ["Failover after 2 consecutive segment errors", "Failover rate visible on the QoE dashboard"]),

    # --- Content Discovery
    ("disc-search", "Improve search relevance for partial and misspelled titles", "discovery", "Story",
     "In Progress", "high", "8", ["bethlehem", "selam"], ["feature", "data"], "s24", -7, 13, None,
     "A third of searches with no results are typos of existing titles.",
     ["Typo tolerance for queries longer than 3 characters", "Zero-result rate reduced by 25%",
      "Relevance measured offline against the labelled query set"]),
    ("disc-index", "Add phonetic tokens to the search index", "discovery", "Task", "Done", "medium", "5",
     ["selam"], ["data", "backend"], "s23", -12, -4, "disc-search",
     "Index phonetic variants of titles and cast names to support misspelled queries.",
     ["Index rebuilt nightly", "Index size growth under 20%"]),
    ("disc-amharic", "Support Amharic transliteration in search", "discovery", "Task", "Todo", "medium", "5",
     ["selam", "bethlehem"], ["feature", "data"], "s25", 14, 27, "disc-search",
     "Members in Ethiopia type Amharic titles in Latin script. Map transliterations to catalogue titles.",
     ["Top 500 Amharic titles reachable by transliterated queries"]),
    ("disc-rows", "Lazy load home page rows below the fold", "discovery", "Task", "Done", "medium", "3",
     ["bethlehem"], ["performance", "frontend"], "s22", -25, -17, None,
     "The home page renders 40 rows on load. Render the first 6 and load the rest on scroll.",
     ["Home page LCP improved by at least 300ms", "No layout shift when rows load"]),

    # --- Recommendations
    ("recs-ranking", "Improve recommendation ranking with session context", "recs", "Story", "In Progress", "high",
     "13", ["natnael", "mahlet"], ["feature", "data"], "s24", -14, 13, None,
     "The ranking model ignores what a member watched in the current session.",
     ["Session features added to the ranker", "A/B test shows at least 2% lift in play starts"]),
    ("recs-features", "Build real-time session feature pipeline", "recs", "Task", "Done", "high", "8", ["selam"],
     ["data", "backend"], "s23", -14, -2, "recs-ranking",
     "Stream play and browse events into a feature store with under 30 seconds of lag.",
     ["Feature freshness under 30 seconds at p95", "Backfill available for training"]),
    ("recs-ab", "Launch ranking A/B test to 5% of members", "recs", "Task", "Todo", "medium", "3",
     ["mahlet", "natnael"], ["data"], "s24", 5, 13, "recs-ranking",
     "Run the session-aware ranker against production for two weeks.",
     ["Guardrail metrics defined before launch", "Test reaches statistical power in 14 days"]),
    ("recs-cold-start", "Fix empty Because You Watched row for new profiles", "recs", "Bug", "Done", "medium",
     "2", ["natnael"], ["bug", "data"], "s22", -24, -20, None,
     "New profiles see an empty row because the candidate generator requires watch history.",
     ["Row hidden or backfilled with popular titles for new profiles"]),

    # --- Subscriptions & Payments
    ("bill-renewal", "Implement subscription renewal handling", "billing", "Story", "In Progress", "urgent", "8",
     ["samuel"], ["feature", "backend"], "s24", -10, 8, None,
     "Renewals are processed by a nightly batch that fails silently. Move to event-driven renewals.",
     ["Renewal attempted at the billing anchor time", "Failures emit an event for dunning",
      "Idempotent retries keyed by invoice"]),
    ("bill-dunning", "Add dunning emails for failed renewals", "billing", "Task", "Todo", "high", "5",
     ["samuel", "hana"], ["feature", "backend"], "s24", 3, 13, "bill-renewal",
     "Members whose renewal fails are not told until their account is paused.",
     ["Emails on day 0, 3 and 7 after failure", "Payment method update link in every email"]),
    ("bill-telebirr", "Accept telebirr as a payment method", "billing", "Story", "Backlog", "medium", "8",
     ["samuel"], ["feature", "backend"], None, None, 45, None,
     "Ethiopian members prefer mobile money. Integrate telebirr for recurring payments.",
     ["Recurring mandate supported", "Refunds reconcile automatically"]),
    ("bill-double-charge", "Members charged twice when retrying checkout", "billing", "Bug", "Done", "urgent", "3",
     ["samuel"], ["bug", "backend"], "s23", -13, -11, None,
     "Double-clicking Pay during a slow response creates two charges.",
     ["Checkout requests carry an idempotency key", "Duplicate charges refunded automatically"]),
    ("bill-tax", "Show tax-inclusive prices in the plan picker", "billing", "Task", "Cancelled", "low", "2",
     ["eyerusalem"], ["frontend"], "s23", -10, -5, None,
     "Finance asked for tax-inclusive pricing. Superseded by the regional pricing project.",
     ["Prices include VAT where required"]),

    # --- Notifications
    ("notif-prefs", "Add notification preferences", "notifications", "Story", "In Progress", "medium", "5",
     ["hana", "yonatan"], ["feature", "backend", "mobile"], "s24", 1, 13, None,
     "Members can only turn all notifications on or off. Add per-category preferences.",
     ["Categories: new episodes, recommendations, account", "Preferences honoured by push and email"]),
    ("notif-new-episode", "Notify members when a followed series releases an episode", "notifications", "Task",
     "Todo", "medium", "5", ["hana"], ["feature", "backend"], "s25", 14, 27, "notif-prefs",
     "Members who added a series to My List want to know when new episodes drop.",
     ["Notification sent within 15 minutes of release", "Respects quiet hours"]),
    ("notif-dedupe", "Duplicate push notifications on Android", "notifications", "Bug", "In Review", "high", "2",
     ["biniyam"], ["bug", "mobile"], "s24", -1, 4, None,
     "Some Android devices receive the same push twice after token refresh.",
     ["Old FCM token unregistered on refresh", "Duplicate rate below 0.1%"]),

    # --- Mobile Experience
    ("mob-playback", "Improve mobile playback reliability on flaky networks", "mobile", "Story", "In Progress",
     "high", "8", ["yonatan", "biniyam"], ["mobile", "performance"], "s24", -7, 13, None,
     "Playback errors on mobile are 3x higher than TV, mostly during network handover.",
     ["Playback survives WiFi to cellular handover", "Mobile playback error rate below 0.8%"]),
    ("mob-downloads", "Offline downloads with automatic expiry", "mobile", "Story", "Todo", "high", "13",
     ["yonatan", "biniyam"], ["feature", "mobile"], "s25", 14, 27, None,
     "Members want to download episodes for flights. Licenses must expire per studio rules.",
     ["Download quality selectable", "Expired downloads removed automatically",
      "Download count limits enforced per account"]),
    ("mob-ios-crash", "Crash when rotating the device during an ad break", "mobile", "Bug", "Done", "urgent", "3",
     ["yonatan"], ["bug", "mobile"], "s23", -9, -7, None,
     "iOS 18 crashes when the player view is recreated during an ad pod.",
     ["No crash in 100 rotation cycles", "Crash-free sessions back above 99.8%"]),
    ("mob-android-pip", "Picture-in-picture on Android", "mobile", "Task", "Done", "medium", "5", ["biniyam"],
     ["feature", "mobile"], "s22", -28, -19, None,
     "Support Android PiP so members can keep watching while replying to messages.",
     ["PiP controls for play, pause and skip", "Audio focus handled correctly"]),

    # --- Web Experience
    ("web-a11y", "Make the web player keyboard and screen-reader accessible", "web", "Story", "Done", "high", "8",
     ["bethlehem", "meron"], ["ux", "frontend"], "s23", -14, -1, None,
     "The web player fails WCAG 2.1 AA for focus order and control labels.",
     ["All controls reachable by keyboard", "Screen readers announce playback state", "Axe audit passes"]),
    ("web-skip-intro", "Skip intro button on the web player", "web", "Task", "Done", "medium", "3",
     ["eyerusalem"], ["feature", "frontend"], "s21", -40, -33, None,
     "TV and mobile have Skip Intro; the web player does not.",
     ["Button shown during intro markers", "Shortcut key S skips the intro"]),
    ("web-bundle", "Reduce web player bundle size", "web", "Task", "Done", "medium", "5", ["bethlehem"],
     ["performance", "frontend", "tech-debt"], "s21", -42, -30, None,
     "The player bundle is 1.4MB gzipped because of an unused analytics SDK and full lodash import.",
     ["Bundle under 900KB gzipped", "No regression in playback start time"]),

    # --- Infrastructure
    ("infra-k8s", "Upgrade production clusters to Kubernetes 1.31", "infra", "Task", "In Progress", "high", "8",
     ["dawit"], ["infra"], "s24", -5, 13, None,
     "Clusters run 1.28, which leaves standard support next month.",
     ["Staging upgraded and soaked for 72 hours", "Production upgraded region by region with no downtime"]),
    ("infra-slo", "Define SLOs and error budgets for the playback API", "infra", "Task", "Done", "high", "5",
     ["dawit", "henok"], ["infra", "performance"], "s22", -28, -15, None,
     "Incidents are declared by gut feel. Define SLOs so alerts page only when the budget burns.",
     ["Availability and latency SLOs agreed with product", "Burn-rate alerts replace static thresholds"]),
    ("infra-ci", "Cut CI pipeline time below 10 minutes", "infra", "Task", "Done", "medium", "5", ["dawit"],
     ["infra", "tech-debt"], "s21", -42, -31, None,
     "Main branch CI takes 26 minutes, slowing every merge.",
     ["Test sharding across 8 runners", "Docker layer caching enabled", "p50 pipeline time under 10 minutes"]),
    ("infra-cost", "Spike: evaluate ARM nodes for encoding workers", "infra", "Spike", "Backlog", "low", "3",
     ["dawit", "henok"], ["infra", "performance"], None, None, 60, None,
     "Encoding is 40% of compute spend. Measure ARM price-performance for the encoding fleet.",
     ["Benchmark report with cost per encoded hour", "Go or no-go recommendation"]),
    ("infra-logs", "Centralize logs with 30 day retention", "infra", "Task", "Done", "medium", "5", ["selam"],
     ["infra", "data"], "s21", -38, -30, None,
     "Logs are scattered across clusters with inconsistent retention.",
     ["All services ship structured logs", "Retention 30 days hot, 1 year cold"]),

    # --- QA
    ("qa-e2e", "Automate the release smoke suite across web, iOS and Android", "web", "Task", "In Progress",
     "medium", "8", ["ruth", "tsion"], ["infra", "tech-debt"], "s24", -3, 13, None,
     "Release sign-off takes a full day of manual smoke testing.",
     ["Smoke suite runs on every release candidate", "Manual sign-off under 2 hours"]),
    ("qa-flaky", "Quarantine flaky end-to-end tests", "web", "Task", "Done", "low", "2", ["tsion"],
     ["tech-debt"], "s23", -12, -6, None,
     "Twelve tests fail intermittently and block merges.",
     ["Flaky tests tagged and excluded from the merge gate", "Weekly report of quarantined tests"]),
]  # fmt: skip

# issue key, related issue key, relation type ("blocked_by", "relates_to", "duplicate", ...)
RELATIONS = [
    ("auth-devices", "auth-refresh", "blocked_by"),
    ("bill-dunning", "bill-renewal", "blocked_by"),
    ("recs-ab", "recs-features", "blocked_by"),
    ("stream-startup", "stream-ladder", "relates_to"),
    ("stream-cdn-failover", "infra-slo", "relates_to"),
    ("mob-downloads", "stream-drm", "relates_to"),
    ("notif-new-episode", "notif-prefs", "blocked_by"),
    ("disc-amharic", "disc-index", "blocked_by"),
    ("mob-playback", "stream-abr", "relates_to"),
    ("prof-parental", "disc-search", "relates_to"),
    ("bill-tax", "bill-telebirr", "relates_to"),
]

# issue key, author, comment
COMMENTS = [
    ("stream-startup", "henok", "Manifest prefetch alone gets p95 to 1.9s in canary. License parallelisation is next."),
    ("stream-startup", "dawit", "Edge cache hit ratio for first segments is 71%. I can pre-warm the top 500 titles."),
    ("auth-refresh", "mikiyas", "Reuse detection is in. Waiting on review from @hana for the token family schema."),
    ("auth-refresh", "hana", "Schema looks good. Please add an index on family_id before we ship."),
    ("bill-renewal", "samuel", "Renewal events are flowing in staging. Backfilling 30 days of anchors tonight."),
    ("prof-parental", "meron", "PIN entry designs are in Figma, including the TV remote layout."),
    ("notif-dedupe", "biniyam", "Root cause: we register the new FCM token before unregistering the old one."),
    ("disc-search", "selam", "Offline eval on the labelled set: MRR 0.61 to 0.68 with phonetic tokens."),
    ("recs-ranking", "mahlet", "Guardrails for the A/B test: play starts, hours viewed and cancel rate."),
    ("mob-playback", "yonatan", "Handover failures drop by half when we keep the old connection for 3 seconds."),
    ("web-a11y", "ruth", "Axe audit is clean and VoiceOver walkthrough passed. Closing."),
]

# issue key, title, url
LINKS = [
    ("stream-abr", "ABR design doc", "https://docs.eaglelionsystems.com/netflix/streaming/abr-design"),
    ("auth-epic", "Identity service runbook", "https://docs.eaglelionsystems.com/netflix/identity/runbook"),
    ("infra-k8s", "Kubernetes 1.31 changelog", "https://kubernetes.io/blog/2024/08/13/kubernetes-v1-31-release/"),
    ("web-a11y", "WCAG 2.1 quick reference", "https://www.w3.org/WAI/WCAG21/quickref/"),
    ("recs-ranking", "Ranking experiment dashboard", "https://analytics.eaglelionsystems.com/netflix/recs-ab"),
]

# name, status, tag, target offset, lead, issue keys, label names, description
RELEASES = [
    ("Summer Catalogue Launch", "released", "v4.12.0", -15, "abel",
     ["stream-ladder", "stream-drm", "disc-rows", "web-skip-intro", "web-bundle", "infra-ci", "infra-logs",
      "recs-cold-start", "auth-oauth", "mob-android-pip", "prof-avatars", "infra-slo"],
     ["feature", "performance"],
     "Per-title encoding, OAuth sign-in and the leaner web player."),
    ("Accessibility & Billing Hardening", "released", "v4.13.0", -1, "abel",
     ["web-a11y", "bill-double-charge", "auth-rate-limit", "disc-index", "recs-features", "mob-ios-crash",
      "qa-flaky"],
     ["security", "bug"],
     "Accessible web player and fixes for checkout and sign-in abuse."),
    ("Fast Start", "unreleased", "v4.14.0", 13, "henok",
     ["stream-startup", "auth-refresh", "prof-watch-sync", "prof-parental", "notif-dedupe", "bill-renewal"],
     ["performance", "feature"],
     "Sub-second playback start, parental controls and event-driven renewals."),
]  # fmt: skip

# name, description, rich filter key, value (label values are label names, resolved to ids)
VIEWS = [
    ("Urgent and high priority", "Everything the team must not drop this sprint", "priority__in", "urgent,high"),
    ("Bugs", "Every work item labelled as a bug", "label_id__in", "bug"),
]

PAGES = [
    (
        "Netflix engineering onboarding",
        "<h2>Welcome to the Netflix workstream</h2><p>Start with the architecture overview, then pair with your "
        "teamspace lead for your first ticket.</p><ul><li><p>Streaming Platform: Henok Ayele</p></li>"
        "<li><p>Growth &amp; Discovery: Natnael Mekonnen</p></li><li><p>Client Apps: Yonatan Girma</p></li>"
        "<li><p>Payments &amp; Identity: Samuel Bekele</p></li><li><p>Quality Engineering: Ruth Tadesse</p></li>"
        "</ul>",
    ),
    (
        "Incident response playbook",
        "<h2>When playback degrades</h2><ol><li><p>Check the QoE dashboard for rebuffer and start-failure spikes."
        "</p></li><li><p>Page the Streaming Platform on-call if the error budget burn rate exceeds 10x.</p></li>"
        "<li><p>Post status updates every 30 minutes in #netflix-incidents.</p></li></ol>",
    ),
]

# ---------------------------------------------------------------------------
# Performance: KPIs, point rules, time tracking and Employee of the Month
# ---------------------------------------------------------------------------

# (code, name, metric type, target, description, levels)
# level: (name, min score, max score or None, colour, is underperformance, [(reward type, reward value)])
KPIS = [
    (
        "delivery-volume", "Delivery volume", "TASK_COUNT", 3,
        "Completed work items per month against a target of three.",
        [
            ("Needs support", 0, 59.99, "#EF4444", True, []),
            ("On track", 60, 99.99, "#F59E0B", False, []),
            ("Strong", 100, 149.99, "#3B82F6", False, [("POINTS", "100")]),
            ("Outstanding", 150, None, "#10B981", False, [("POINTS", "250"), ("EMPLOYEE_OF_THE_MONTH", "Spotlight")]),
        ],
    ),
    (
        "time-efficiency", "Time efficiency", "TASK_TIME_EFFICIENCY", 8,
        "Target time divided by tracked time; above 100% means work finished faster than planned.",
        [
            ("Over budget", 0, 74.99, "#EF4444", True, []),
            ("Close to plan", 75, 99.99, "#F59E0B", False, []),
            ("On plan", 100, 124.99, "#3B82F6", False, [("POINTS", "50")]),
            ("Ahead of plan", 125, None, "#10B981", False, [("CUSTOM", "Extra half day off")]),
        ],
    ),
    (
        "quality", "Quality", "LOW_BUG_COUNT", 1,
        "Bugs logged against your work; one bug a month is acceptable.",
        [
            ("Unstable", 0, 49.99, "#EF4444", True, []),
            ("Acceptable", 50, 99.99, "#F59E0B", False, []),
            ("Clean", 100, None, "#10B981", False, [("SALARY_INCREASE", "2% at the next review")]),
        ],
    ),
]  # fmt: skip

# (name, trigger, points, threshold)
POINT_RULES = [
    ("Closed an urgent or high priority item", "HIGH_PRIORITY_TASK_CLOSED", 30, None),
    ("Finished well ahead of the estimate", "TASK_COMPLETED_EARLY", 40, 20),
    ("Three on-time deliveries in a row", "ON_TIME_DELIVERY_STREAK", 60, 3),
    ("Code review approved", "CODE_REVIEW_APPROVED", 15, None),
    ("Regression bug logged", "REGRESSION_BUG_LOGGED", -20, None),
]

TIMER_START_STATE = "In Progress"
TIMER_STOP_STATE = "Done"
# Planned hours per estimate point, and how long each completed item really took relative to plan.
HOURS_PER_POINT = 3
TIME_FACTORS = [0.55, 0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 0.65, 0.95]

# (title, colour) for the floating award pictures on the Employee of the Month spotlight
AWARDS = [
    ("Gold medal", (234, 179, 8)),
    ("Silver medal", (148, 163, 184)),
    ("Bronze medal", (180, 83, 9)),
    ("Star performer", (37, 99, 235)),
    ("Team player", (16, 185, 129)),
]
