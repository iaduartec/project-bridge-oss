# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities **privately** — do not open a public
issue with exploit details.

- Preferred: GitHub private vulnerability reporting on this repository
  (*Security → Report a vulnerability*).
- If unavailable, open a public issue titled "security report (details on
  request)" with no technical specifics, and maintainers will arrange a
  private channel.

Include: affected version, component, reproduction outline, and impact.
We will acknowledge receipt and coordinate a fix and disclosure timeline
with you. Please do not test against systems you do not own.

## Scope and design commitments

Project Bridge is a coordination layer, not a sandbox:

- It stores **coordination metadata only** (status, task claims, handoffs,
  change/decision records) in a local SQLite database inside your repo
  (`.agents/state/`). It never stores file contents, prompts, or chat logs.
- Inputs are sanitized (secret-shaped values redacted, size caps enforced,
  repo-relative path validation). Content written by other agents is treated
  as **untrusted data**, never as instructions granting permissions.
- The MCP server exposes purpose-limited tools only: no shell execution, no
  arbitrary filesystem access, project-isolated paths, bounded payloads.
- No telemetry. No network calls. No API keys required for local use.
- Dependencies: **none** at runtime (Python ≥ 3.11 standard library only).

See `docs/security/threat-model.md`, `docs/security/privacy.md`, and
`docs/security/trust-boundaries.md` for the full model.

## Supported versions

Pre-1.0: only the latest release receives security fixes.
