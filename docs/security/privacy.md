# Privacy

**Date:** 2026-12-13.

## What Project Bridge stores

In `<repo>/.agents/state/project-bridge.sqlite` (local, gitignored):

- Agent slugs and session IDs you (or your clients) supply.
- Task names/scopes, claim timestamps/TTLs, branch names, git HEAD
  revisions, worktree paths (absolute paths of *your* repo on *your*
  machine — inside the local DB only).
- Short structured summaries you or your agents record (changes, decisions,
  handoffs, test evidence strings) — **after** secret-shaped values are
  redacted and size caps applied.
- Adapter observations: client name/version strings from MCP handshakes and
  hook invocations, config hashes, timestamps. Hook *payload contents* are
  never persisted (identity fields only).

## What it never stores

File contents, prompts, chat transcripts, credentials (redacted if
mistakenly supplied), or anything transmitted anywhere: **there is no
network code path** — no telemetry, no analytics, no update checks, no
crash reporting. The engine/server import no networking modules (asserted
by tests).

## Who can see the data

Anyone/anything with read access to your workstation/repo directory —
including other agents you run locally, which is the point. The database is
not encrypted at rest (SQLite default). If your summaries might contain
sensitive project detail, treat `.agents/state/` like source code: keep it
out of git (the installer gitignores it), out of shared backups/sync
folders, and review `bridge export` output before sharing it.

## Sharing / deletion

- `bridge export` writes a JSON snapshot wherever you point it — review
  before distributing.
- `bridge uninstall --purge-state` deletes `.agents/state/` entirely.
- Deleting the repo deletes the ledger with it. Nothing survives elsewhere.
