# Architecture

Project Bridge is a coordination layer, not an agent and not a Git
replacement. One sentence version: **deterministic Python + SQLite storing
coordination metadata, exposed via CLI and an MCP stdio server, discovered
by whatever agent clients you run.**

## Layout

```
src/project_bridge/
  bridge.py     engine: config, root discovery, SQLite schema/migrations,
                sanitization, claims, handoffs, ledger, registry, export
  server.py     MCP stdio JSON-RPC server (16 tools)
  doctor.py     evidence-based diagnostics (config/backend/discovery/receipts)
  adapter.py    lifecycle-hook adapter (receipts, status injection)
  cli.py        `bridge` console script (user commands + legacy delegation)
  installer.py  init/integrate/uninstall (merges, backups, dry-run, kit mode)
  templates/    package data: AGENTS.md/gitignore blocks, hook/MCP templates,
                OpenCode plugin TS, kit-mode bash wrappers
tests/          unittest suites + script suites (engine/protocol/doctor/
                adapter/agy/e2e/package)
benchmarks/     reproducible local benchmark (bench.py)
examples/       runnable two-agent handoff demo
integrations/   per-client config snippets + notes (human reference;
                `bridge init/integrate` generates the live files)
docs/           this documentation set
```

## Data model (SQLite schema v4)

DB: `<repo>/.agents/state/project-bridge.sqlite` (WAL). Config:
`<repo>/.agents/config/bridge.json` (durable, versioned by you).

| Table | Purpose |
| --- | --- |
| `schema_version` | migration marker (v1→v4 supported) |
| `changes` | change ledger: agent, summary, files, tests, decisions, issues, next action, git head/branch, dedup `event_id` |
| `claims` | advisory task locks: task, scope, session, TTL expiry, branch/worktree/base revision |
| `decisions` | durable technical decisions with git refs |
| `handoffs` / `handoff_results` | typed work items + structured results (state machine below) |
| `handoff_sequence` | monotonic `H-000001` ids |
| `task_outcomes` | owner-declared task state; `verified` binds a revision fingerprint + requires test evidence |
| `adapter_observations` | doctor receipts: component, config hash, bridge/client versions, timestamp |

Migrations are explicit transactional DDL with a pre-migration backup
created through SQLite's backup API. v4 drops agent CHECK enums (v3 and
earlier DBs auto-migrate; validated against a private-engine v3 DB).

## Core invariants

- **Git is authoritative.** Bridge records git HEAD/branch/revision refs
  but never reads file contents into storage and never writes code.
- **Claims are advisory.** Atomic (`BEGIN IMMEDIATE`) conflict detection
  over task + scope overlap; TTL leases; expired claims are visible as
  abandoned and recoverable. Git resolves real conflicts.
- **Handoff state machine:** `pending → accepted → in_progress →
  completed`, with `declined`/`cancelled` from participant actions;
  terminal states final. Only the recipient accepts/completes; only
  sender/recipient cancel.
- **Sanitize everything stored:** secret-shaped values redacted, length
  caps, secret-path rejection, symlink-resolved repo confinement.
- **Compact context budget:** `status_max_bytes` (default 2048) bounds the
  injected status; counts are limited per section.
- **Evidence-based doctor:** configuration validity, backend probe, CLI
  discovery, and observed real-client operations are separate verdicts;
  receipts require a matching config hash, current versions, ≤24 h
  freshness, and a non-probe client identity.

## Agent identity

Slugs, not products. Known: `codex`, `opencode`, `agy`, `claude-code`,
`gemini-cli` (binary map for `--version`/probes). Any other slug matching
`[a-z][a-z0-9_-]{0,29}` works for claims/handoffs immediately.
Detection order: explicit → `PROJECT_BRIDGE_AGENT` → client env vars →
parent-process inspection (Linux `/proc`, guarded) → `unknown`.
Stable session IDs (`session_id` argument or client env) are required for
claim ownership; legacy agent-only identity cannot claim.

## Distribution modes

1. **Package mode** (default): `uv tool install project-bridge-oss` →
   `bridge` on PATH; MCP configs call `bridge mcp`. Root discovery:
   `PROJECT_BRIDGE_ROOT` → git toplevel from cwd.
2. **Kit mode** (`bridge init --kit`): engine files copied to
   `.agents/project-bridge/` + `.agents/scripts/` wrappers copied;
   hooks/MCP call those copies. For offline/no-PyPI environments.
   Both modes share the same DB format and config layout.

## Performance shape

No daemon; every operation is a short CLI/MCP call opening SQLite.
Measured 2026-12-13 (see `benchmarks/bench.py`): status ~5.6 ms median,
record ~4.4 ms, claim+release ~3.7 ms, handoff cycle ~12.3 ms, context
481 B of 2048 B budget. Coordination overhead is intentionally far below
the cost of an agent re-deriving state — and we publish only reproducible
local numbers, never invented savings.
