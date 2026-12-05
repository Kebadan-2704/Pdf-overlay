# Security Policy

## Supported Versions
The `main` branch and latest tagged release receive security updates.

## Reporting a Vulnerability
Please **do not** open public GitHub issues for security vulnerabilities (authentication bypass, path traversal, active PDF execution, SSRF, or injection flaws).

Instead, report vulnerabilities privately to the repository maintainers via GitHub Security Advisories or private maintainer contact with:
- Affected component/endpoint and reproduction steps
- Proof-of-concept payload (sanitized, without sensitive third-party documents)
- Impact assessment

## Built-In Defensive Controls
- Extension, MIME, and magic-byte validation on all uploads with streaming size limits
- Active PDF hazard inspection (`/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`, `/SubmitForm`, `/GoToR`, hex-encoded names)
- Optional ClamAV `INSTREAM` scanning (`CLAMAV_ENABLED=true`)
- Isolated per-job temporary working directories with guaranteed cleanup
- Private filesystem storage with HMAC-SHA256 expiring download links verified against resource ownership
- Strictly local deterministic processing by default (no external AI calls without explicit enablement & consent)
