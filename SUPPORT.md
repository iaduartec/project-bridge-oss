# Support

Project Bridge is maintained by volunteers in their spare time. Please check
before asking — most configuration questions are answered in the docs.

## Before opening an issue

1. `bridge doctor` — it diagnoses config, SQLite integrity, integrations,
   and whether real client operations have been observed. Its output is safe
   to paste (no secrets by design).
2. `docs/troubleshooting.md` — common failure modes (Codex trust, Claude
   `.mcp.json` approval, untrusted folders, OpenCode daemon).
3. `docs/getting-started.md` and `docs/integrations.md`.

## Where to ask

- **Bug / regression:** GitHub issue with the bug template.
- **Integration question:** issue with the integration template or a
  Discussion if enabled.
- **Security vulnerability:** see `SECURITY.md` — never public issues.
- **Feature ideas:** feature-request issue template.

## Expectations

- Best-effort support; no SLA.
- Pre-1.0 releases may change APIs; schema migrations are handled for
  `.agents/state/` databases (see `CHANGELOG.md`).
