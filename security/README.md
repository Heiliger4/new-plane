# Security

```
security/
├── audits/     the security audit and checklist, with their PDF reports
├── config/     scanner configuration: gitleaks.toml (secret scanning), trivyignore.yaml (accepted vulnerabilities)
├── guides/     how security features work (e.g. api-response-encryption.md)
├── tools/      helper tools: build_report_pdf.py, decrypt-api-response.py, postman-decrypt-response.js
└── private/    your local security notes: ignored by git, never committed
```

- **CI** is Jenkins (`infrastructure/jenkins`): `infrastructure/jenkins/Jenkinsfile` runs every check below on each new
  commit on `main` and fails the build on any finding.
- **Secret scanning** runs on every commit (`.husky/pre-commit`) and in CI over the full history, both with
  `config/gitleaks.toml`.
- **Code scanning** (Semgrep) checks the Python and TypeScript code in CI and fails on any finding. A finding that is safe after review is marked on the line above it with
  `nosemgrep: <rule>` and a comment saying why; never to get a pass.
- **Vulnerability scanning** (Trivy, pnpm audit, pip-audit) runs in CI; an accepted finding goes in `config/trivyignore.yaml` with a reason
  and an expiry date.
- Rebuild a report PDF after editing its Markdown:
  `python3 security/tools/build_report_pdf.py security/audits/SECURITY-CHECKLIST.md security/audits/Security-Checklist-Report.pdf`
- Reporting a vulnerability: see [.github/SECURITY.md](../.github/SECURITY.md).
