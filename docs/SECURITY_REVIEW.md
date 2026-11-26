# Phase 5 — Security boundaries and residual risks

The project is a **localhost-only educational demo with fictional data**.
It must not be deployed with real patient records without significant
additional engineering and an independent security assessment.

## Controls checked

- PBKDF2-SHA256 hashed passwords, 600,000 iterations and randomly generated salts.
- Administrator/receptionist authorization checked on protected GET and POST routes.
- Signed, HTTP-only session cookies, `SameSite=strict`, 1-hour max age.
- CSRF tokens on state-changing form requests.
- Basic IP-based login-attempt throttling and active-account checks.
- Parameterized SQLite values; table and editable column names allowlisted.
- Database foreign keys, validity constraints, and appointment overlap triggers.
- Validation on patient, professional, service, appointment and outcome fields.
- Clickjacking, MIME sniffing, referrer and content-security response headers.
- Database connections closed on context-manager exit (Windows compatibility).
- No generated credentials, local SQLite database or environment secrets committed.

These controls are covered by tests in `tests/test_security.py`,
`tests/test_connections.py`, and earlier tests.

## Remaining limitations

1. **No HTTPS service or reverse proxy is provided.** The supplied launchers
   listen only on `127.0.0.1`; do not expose this service publicly.
2. **No production user lifecycle:** no password reset, MFA, account lock policy,
   central identity provider, formal audit-retention process, or emergency access.
3. **Login throttling is per-process/in-memory and per-IP.** It is neither
   distributed nor suitable for a public internet threat model.
4. **SQLite files are not encrypted at rest.** No configured encrypted backups,
   data-retention, deletion, disaster recovery, or healthcare compliance controls.
5. **No independent penetration test, vulnerability assessment, load/saturation
   test, or multi-browser accessibility certification has been completed.**
6. **No production operations:** no alerting, monitoring, controlled deployment,
   TLS key lifecycle, centralized audit logging, or incident response process.
7. **Synthetic records only.** Forms store administrative details, not real
   medical diagnoses or treatment records.
8. **Application secrets:** set a stable `RIVERSIDE_SESSION_SECRET` in a real
   HTTPS environment if needed; the demo uses an ephemeral secret by default.

## Acceptance

The recorded checks provide meaningful confidence for **local demonstration**
only. Do not label the system consumer-ready, healthcare production-ready,
security-certified or compliant with a regulatory framework.
