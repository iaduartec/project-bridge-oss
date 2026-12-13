# Architecture audit — private kit (v1.2.0) and OSS edition (0.1.0a1)

**Date:** 2026-12-13. Source: full read of `iaduartec/project-bridge`
(single commit `6039a77`, ~4,800 lines incl. tests).

## Private kit as found

```
bin/project-bridge          installer/upgrader/doctor (383 lines, stdlib)
lib/project-bridge/
  bridge.py                 engine + mini-CLI (1,820 lines)
  server.py                 MCP stdio server, 15 tools (481 lines)
  doctor.py                 evidence-based diagnostics (261 lines)
  adapter.py                lifecycle hooks adapter (73 lines)
  test_*.py                 6 suites (2,300+ lines)
  VERSION                   1.2.0
lib/scripts/                bash wrappers (bridge/doctor/status/agy/opencode)
lib/templates/              AGENTS.md block, gitignore block, bridge.json,
                            Codex MCP TOML + hooks, OpenCode MCP + plugin TS,
                            AGY hooks + plugin MCP
```

Distribution model: **copy-in kit** — files copied into each target repo
under `.agents/`; nothing installed globally; no symlinks, no daemon.
State: `<repo>/.agents/state/project-bridge.sqlite` (gitignored).
Config: `<repo>/.agents/config/bridge.json` (schema_version 1, nested +
legacy-flat compatible loading).

## Engine (`bridge.py`) — strengths verified

- SQLite WAL, `busy_timeout`, FK on; transactions via `BEGIN IMMEDIATE`;
  migrations are explicit DDL inside a transaction (no `executescript`);
  pre-migration backup via SQLite backup API. Schema v3 in private:
  `changes`, `claims`, `decisions`, `handoffs`, `handoff_results`,
  `handoff_sequence`, `task_outcomes`, `adapter_observations`.
- Sanitization: secret-assignment/value regex redaction, length caps,
  list caps; secret-path rejection (`.env*`, `credentials/`, `secrets/`,
  `.pem/.key/.p12/.pfx`); symlink-resolved repo-relative path validation.
- Claims: atomic conflict detection over task identity + scope overlap
  (normalizes historical lexical scopes), TTL leases, stable-session
  ownership required, renewal by owner.
- Handoffs: strict state machine, recipient-only accept/complete,
  participant-only cancel, dedup by `(project_id,event_id)` unique partial
  indexes, source-state-changed warnings, structured results with validated
  findings (severity/file/line/summary).
- Verification semantics: task `verified` requires test evidence and binds
  to a revision fingerprint (HEAD + diff + untracked contents, excluding
  state dir); stale verification is surfaced by `get_tasks`.
- Adapter receipts: observations bind agent+component+config_hash+
  bridge_version+client version with 24 h freshness in doctor; probes and
  test harnesses cannot certify operations.
- Root discovery is portable (env → module location → git → walk-up), no
  hardcoded machine paths in engine code. Concurrency: ThreadPoolExecutor
  stress in tests passes (57-check suite).

## Engine — limitations found

1. **Agent set hardcoded** in Python constants, DB CHECK constraints
   (schema ≤3), MCP enums, doctor loops, and status text. Adding an agent
   (Claude Code, Gemini CLI) required coordinated changes everywhere and a
   schema migration. → OSS: schema v4 + slug validation (see audit/oss-readiness).
2. **`bridge.py` is both library and CLI** (`_cli` with hook-specific
   commands `agy-stop`, `agy-preinvocation`, `call`). Works, but no
   user-facing subcommands for claim/handoffs/agents/export.
3. **MCP protocol pinned to 2024-11-05** and echoed blindly to clients;
   modern (2026-07-28) clients rely on dual-era fallback. No
   `server/discover`. → OSS: negotiation capped at implemented legacy
   revisions + `server/discover`.
4. **`get_handoffs` has a write side-effect** (marks completed handoffs as
   acknowledged when the sender reads them). Acceptable for the MCP flow,
   surprising for exporters. → OSS export reads the DB directly.
5. **No retention/compaction**: tables grow unbounded (mitigated by caps on
   reads and compact status budget, not storage). Known debt.
6. `/proc` parent-process agent detection is Linux-only (guarded; harmless
   elsewhere, detection falls back to env/`unknown`).
7. `client_runtime_version` shelled out to `[agent, --version]` — wrong for
   agents whose binary differs from their slug (claude-code→`claude`).
   → OSS: binary map.

## MCP server (`server.py`)

Hand-rolled JSON-RPC 2.0 stdio: initialize/ping/tools-list/tools-call,
notifications ignored, unknown methods → -32601. Strict input schemas
(`additionalProperties: false`), 16 KB result truncation, errors returned as
`isError` text instead of crashing. Receipts recorded on successful
(non-probe, real-client) tool calls with loaded-config/loaded-version
certification. Root resolution prefers env, then kit layout, then git.

Weaknesses: no argument validation beyond schemas (clients may not enforce
them — engine re-validates everything that matters); `ping` before
initialize handled; modern-revision clients hit method-not-found on
`server/discover` (fixed in OSS).

## Doctor (`doctor.py`)

Evidence ladder per agent: executable → configuration syntax → backend MCP
probe (labelled "not client") → CLI discovery (Codex/OpenCode) → operation
receipts (fresh ≤24 h, config-hash match, non-probe client name). Exit
codes 0/1/2 (+`--strict`). Storage checks include `quick_check` and a
write+rollback probe; also verifies state DB is git-ignored.

Notable: disabled agents were reported **FAIL** ("integration disabled"),
which made the default all-enabled template the only quiet path — OSS
changes this to PASS-not-checked (intentional divergence, test updated).

## Adapter (`adapter.py`) + OpenCode plugin

Adapter: identity-only stdin parsing (≤256 KiB, no payload persistence),
kit-root pinning (inherited `PROJECT_BRIDGE_ROOT` cannot redirect writes),
OpenCode plugin source-hash guard, Stop/PreInvocation output contracts per
client. `test_adapter.py` expects the plugin to drive `adapter.py`
components `plugin`/`idle` — but the shipped kit template
`opencode_plugin.ts` called `bridge.py auto-record` directly and produced
**no receipts**. Template/test drift in the private kit; fixed in OSS
(reported in CHANGELOG as a change, with new plugin template).

## Installer (`bin/project-bridge`)

Copy-in install/upgrade with marker-block merges (AGENTS.md, .gitignore,
.codex/config.toml), bridge-owned JSON overwrite rule, OpenCode V1→V2
`mcp.servers` migration, timestamped backup with ROLLBACK.md, never commits.
Never overwrites project `bridge.json`, SQLite state, or user AGENTS.md
content. Runs the target's doctor at the end; reports PARTIAL honestly
(doctor problems / Codex hook trust pending).

Weaknesses: no dry-run; no uninstall; shell-only wrappers
(`.agents/scripts/bridge` etc.) assume POSIX `sh`/`bash` and `python3` on
PATH; templates hardcode the kit path model (by design).

## Tests (private baseline, measured 2026-12-13)

| Suite | From kit repo root | Reason |
| --- | --- | --- |
| test_bridge.py | **57 passed, 0 failed** | Self-contained temp repos. |
| test_protocol.py | **16 OK** | Imports sibling modules. |
| test_doctor.py | 13 ERROR | Fixture copytrees `<repo>/.agents/...` (installed layout assumed). |
| test_adapter.py | 6 ERROR | Same assumed layout. |
| test_agy.py | FAIL | Assumes `<repo>/.agents/scripts/agy-project`. |
| test_coordination_e2e.py | FAIL | Assumes installed `<repo>/.agents/hooks.json` + server at `.agents/project-bridge/server.py`. |

README claimed `for t in lib/project-bridge/test_*.py; do python3 "$t"; done`
— misleading from the kit root (suites target an *installed* project).
OSS adapts all suites to stage fixtures via the installer (see
`docs/audit/oss-readiness.md`); all green from a clean checkout.

## OSS edition architecture (0.1.0a1)

Same engine core, packaged: `src/project_bridge/{bridge,server,doctor,
adapter,cli,installer}.py` + `templates/` package data. Two distribution
modes from one source tree: pip package (`bridge` console script) and kit
copy (`bridge init --kit`). Same DB path/format; schema v4 migration path
v1→v4. Details in `docs/architecture.md`.
