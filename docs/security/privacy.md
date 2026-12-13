# Privacy

**Date:** 2026-12-13.

## What Project Bridge stores

In `<repo>/.agents/state/project-bridge.sqlite` (local, gitignored):

- Agent slugs and session IDs you (or your clients) supply.
- Task names/scopes, claim timestamps/TTLs, branch names, git HEAD
  revisions, worktree paths (absolute paths of *your* repo on *your*
  machine, potentially also visible in exports).
- Short structured summaries you or your agents record (changes, decisions,
  handoffs, test evidence strings). Size limits and pattern-based
  redaction cannot catch every secret.
- Adapter observations: client name/version strings from MCP handshakes and
  hook invocations, config hashes, timestamps. Hook *payload contents* are
  never persisted (identity fields only).

## What leaves the machine

The engine has no built-in telemetry or model calls. It does not automatically
archive chats or source files. Anything supplied in free text may be stored.
Clients, hooks and commands launched by live doctor can access external
services. Review them and their provider settings before use.

## Who can see the data

Anyone/anything with read access to your workstation/repo directory —
including other agents you run locally, which is the point. The database is
not encrypted at rest (SQLite default). If your summaries might contain
sensitive project detail, treat `.agents/state/` like source code: keep it
out of git (the installer gitignores it), out of shared backups/sync
folders, and review `bridge export` output before sharing it.

## Sharing and retention

History grows until you remove it. There is no automatic pruning.
`bridge export` includes status and up to 50 entries per category
(changes, tasks, decisions and handoffs). It has no matching import
command. Treat it as sensitive and keep it outside version control.

For recovery, stop all clients and writers, copy the entire `.agents/state/`
directory including any SQLite sidecars to private storage, and verify
the copy separately before removing anything. Installer backups cover
configuration, not ledger history. A pre-migration SQLite backup is a
snapshot of an older schema.

`bridge uninstall` retains state. The explicit `--purge-state` option deletes
the entire state directory. Copies, sync folders and exports can survive.
