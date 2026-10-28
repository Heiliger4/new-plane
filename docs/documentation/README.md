# Eaglelion Project Documentation

The engineering documentation for Eaglelion, Eaglelion System Group's project-management and performance platform.

| #   | Document                                                                              | What it covers                                                                                            |
| --- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| 1   | [High-Level Design](01-high-level-design.md)                                          | Architecture, main components, data stores, deployment setup, key decisions                               |
| 2   | [Low-Level Design](02-low-level-design.md)                                            | Module structure, database schema, API endpoints, data flow, error handling                               |
| 3   | [Maintenance](03-maintenance.md)                                                      | Setup, environment variables, runbook, deployment and rollback, known issues                              |
| 4   | [Testing](04-testing.md)                                                              | How to run the tests, what they cover, coverage expectations                                              |
| 5   | [Security](05-security.md)                                                            | Authentication, authorization, secrets handling, data privacy                                             |
| 6   | [Changelog and Architecture Decisions](06-changelog-and-decisions.md)                 | What changed when, and why we built things this way                                                       |
| –   | [Session note](session-note.md)                                                       | A prompt to continue the test-coverage work in a new Claude session, and where it stands                  |
| 7   | [CI/CD and Kubernetes guide](ci-cd/guide.md) ([PDF](ci-cd/guide.pdf))                 | GitLab → Jenkins → Docker Hub → Argo CD, QA and prod on Kubernetes: daily use, release, rollback, restore |
| 8   | [Moving to the 2 VPS](ci-cd/vps-migration.md) ([PDF](ci-cd/vps-migration.pdf))        | The VPS day, step by step (kubeadm, bootstrap, GitLab, TLS, checks)                                       |
| 9   | [CI/CD plan](ci-cd/ci-cd-kubernetes-plan.md) ([PDF](ci-cd/ci-cd-kubernetes-plan.pdf)) | The agreed design and what changed while building it                                                      |
| –   | [CI/CD handover](ci-cd/HANDOVER.md)                                                   | Where the CI/CD work stands, for a new Claude session                                                     |

Related material elsewhere in the repository:

- Product guide and workflows: `docs/product/`
- Feature specifications (PRD, implementation, security per feature): `docs/features/`
- API reference (Postman collection): `docs/api/postman/`
- Security audit and checklist: `security/audits/`
- Infrastructure details: `infrastructure/README.md`, `infrastructure/vault/README.md`, `infrastructure/jenkins/README.md`

Keep these documents current: update them in the same branch as the change they describe, and add an entry to the
changelog (and a decision record when the change is a design choice).
