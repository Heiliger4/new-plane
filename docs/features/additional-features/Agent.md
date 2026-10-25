# AI Agent Guidelines & Non-Breaking Execution Policy

## 1. Core Directives for AI Coding Agents

When working on the **Developer Performance & Time Tracking Module** within `plane-custom`, all AI agents MUST adhere to these strict development rules:

### 1.1. Non-Breaking & Non-Destructive Principles

1. **DO NOT modify existing source code** before baseline approval.
2. **DO NOT delete or overwrite existing Django migrations**. Always generate new additive migration files.
3. **DO NOT mutate core database tables**. All new fields and features MUST use additive, decoupled model relationships (`OneToOneField` or `ForeignKey`).
4. **Strict Single-State Rule**: `is_timer_start` and `is_timer_stop` flags MUST be enforced as singletons per project in `StateTimerConfig.save()`.
5. **DO NOT overwrite `automatic_duration_seconds`** when a manual time entry is applied. Both automatic and manual values MUST be preserved.
6. **DO NOT modify historical `KPIEvaluation` rows** when an Admin updates a KPI configuration or reward rule.

### 1.2. Package & Build Hygiene

1. Use `pnpm` exclusively. Never run `npm` or `yarn`.
2. Use `workspace:*` for internal package imports and `catalog:` for external dependencies.
3. After editing any files in `packages/constants`, `packages/types`, `packages/ui`, or `packages/shared-state`, ALWAYS run `pnpm build` to compile distribution binaries into `./dist/`.

### 1.3. Code Quality & Linting

- Run `pnpm check:lint` and `pnpm check:format` before pushing changes.
- Format files using `pnpm exec oxfmt` and lint using `pnpm exec oxlint`.
