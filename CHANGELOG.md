# Changelog

All notable changes to Project Bridge are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/) (pre-1.0:
minor may break).

## [Unreleased]

## [0.1.0b1] — 2026-12-14

First beta candidate. No interface changes from 0.1.0a7.

### Fixed
- `bridge doctor` no longer reports a valid Codex configuration as FAIL
  on native Windows, where no POSIX `sh` exists for hook syntax checks
  (found during native Windows validation; POSIX behavior unchanged).

### Added
- `project-bridge` console-script alias: a collision-free entry point
  for service/MCP configurations whose PATH may resolve the stock Linux
  `bridge` (iproute2) instead of Project Bridge. `bridge` remains the
  default name everywhere for backward compatibility.

### Changed
- Compatibility tiers formalized (Tier 1 Codex/OpenCode verified,
  Tier 2 Claude/Gemini/AGY experimental, Tier 3 generic MCP) in
  `docs/integrations.md`; Windows native validation recorded in the
  compatibility matrix.

## [0.1.0a7] — 2026-12-13

Security release. No CVE is assigned and no exposure incident is known;
this ships the SQLite permission hardening as an upgrade for existing
installations.

### Security
- The coordination ledger (`.agents/state/project-bridge.sqlite`),
  its WAL/SHM sidecars, pre-migration backups, exports and backups are
  now owner-only (0600; state directory 0700) on POSIX, from the moment
  of creation. Databases created by older versions (which used default
  0644 permissions) are tightened automatically the next time any Bridge
  command opens the project after upgrading; on Windows, permissions
  continue to follow the user-profile ACLs. To mitigate before
  upgrading: `chmod 600 .agents/state/project-bridge.sqlite*`.

### Added
- `bridge backup` / `bridge restore`: restorable, checksummed snapshot
  of the full coordination ledger for transferring state between clones
  (matched by project id, validated before restore, refused against a
  non-empty target without `--force`, idempotent). Distinct from the
  informational `bridge export`, and not a live sync mechanism.
- MCP `tools/list` now carries per-tool annotations (`readOnlyHint`, and
  `destructiveHint: false` for reads) so generic clients can apply
  least-privilege approval policies.

### Changed
- Python 3.14 added to the CI matrix (Linux and Windows) and package
  classifiers; compatibility tiers (Tier 1 verified / Tier 2 experimental
  / Tier 3 generic MCP) documented in `docs/integrations.md`.
- CI: the ARM64 leg now uses the supported native `ubuntu-24.04-arm`
  runner (the `ubuntu-24-arm` label used briefly after 0.1.0a6 never
  started) and asserts `RUNNER_ARCH=ARM64` / `aarch64` before installing.

## [0.1.0a6] — 2026-12-13

### Fixed
- OpenCode package-mode integration now resolves one chosen Bridge
  installation coherently for both MCP and the plugin, even when the
  OpenCode service PATH differs from the terminal's and the system
  `python3` cannot import `project_bridge` (uv/pipx-isolated installs
  previously failed with `ModuleNotFoundError`, and MCP could load a
  different `bridge` from the service PATH). `bridge init` /
  `bridge integrate opencode` record the running interpreter and package
  path in gitignored `.agents/config/local.json` and a same-named
  `.opencode/opencode.json` MCP override; the shared, versioned
  `opencode.json` entry stays `["bridge", "mcp"]` and unchanged. If the
  local files are missing (fresh clone), plugin and MCP fall back to the
  previous PATH behaviour; re-running init refreshes the pin after
  reinstalling or moving Bridge. Kit mode is unchanged and now drops a
  stale package-mode local override when switching modes.
- `bridge doctor` probes the effective OpenCode command (local override
  when present) and OpenCode receipt hashes now include the local
  resolution files, so receipts minted under a previous installation are
  not credited after re-pinning. Plugin and MCP receipts with different
  Bridge versions are never combined into one verified integration.

### Changed
- Re-running init updates a pristine previously shipped OpenCode plugin
  template automatically; locally edited plugins still conflict for
  manual review. Existing projects: upgrade Bridge, then re-run
  `bridge init --agents opencode` (see `docs/integrations.md`).
- Codex hooks now route through the lifecycle adapter (via a committed
  stdlib launcher and the same per-machine local resolution) and mint
  `start`/`stop` receipts; previously `bridge context`/`bridge
  auto-record` recorded changes but credited no hook operation. The
  SessionStart matcher also covers `compact`/`fork`, and a synchronous
  SessionEnd snapshot closes the gap left when an async Stop hook is
  cancelled at session end. Hook definitions changed, so Codex requires
  re-review in `/hooks` after upgrading; pristine previous hooks update
  automatically on re-init. A hidden `bridge adapter` dispatch backs the
  launcher's PATH fallback.
- `bridge doctor` warns (`<agent>.install-consistency`) when a bare-name
  MCP command resolves on PATH to a different Bridge version than the
  selected one, and validates Codex hook matchers (and SessionEnd when
  present) as part of configuration validity.
- Added a `project-bridge-oss` console-script alias so the MCP Registry's
  reconstructed `uvx project-bridge-oss` command runs this package, plus
  an OIDC workflow publishing `io.github.iaduartec/project-bridge`.

## [0.1.0a5] — 2026-12-13

### Security and compatibility
- Reject linked managed paths and SQLite sidecars before use. Review existing
  links before upgrading. Keep trusted checkouts private during installation.
- Preserve mixed hooks and malformed JSON for manual resolution. Preview kit
  removal and state purges, and reject per-agent purges of shared state.
- Redact bearer credentials before matching assignments and filter text lists.
  This does not scrub existing records. Review old exports before sharing.
- Validate modern MCP client capabilities and malformed tool calls before
  dispatch. Legacy initialization remains supported. Align AGY plugin commands
  with the selected installation mode.

### Documentation
- Add the Codex → OpenCode → Codex live review, terminal demo, comparative
  recovery benchmark and MCP Registry ownership marker.

## [0.1.0a4] — 2026-12-13

### Changed
- Start with a temporary Git repository and a complete review handoff in
  both READMEs. The demos release claims and clean up their workspaces.
- Document offline setup, client evidence and the limits of JSON export.

### Fixed
- Preserve other clients' markers on single-agent uninstall, back up before
  removal and retain edited standalone plugins and hooks for review.
- Keep installer backups distinct for operations in the same second.
- Use the copied MCP launcher in Claude Code and Gemini CLI kit configs.
- Handle empty client version output in doctor.
- Report MCP discovery and cache metadata, reject unsupported per-request
  versions and isolate modern client identity from legacy sessions.

## [0.1.0a3] — 2026-12-13

Distribution renamed `project-bridge` → `project-bridge-oss` to match
the registered PyPI Trusted Publisher exactly (PyPI rejected uploads
for `project-bridge` despite the name returning 404). Product brand,
Python module (`project_bridge`) and CLI (`bridge`) are unchanged.
Identical package code to 0.1.0a2 apart from the distribution name
and version metadata.

### Added
- Release workflow (`.github/workflows/release.yml`): tag-triggered build,
  SHA-256 checksums, GitHub Release, PyPI Trusted Publishing via OIDC.
- Private GitHub repository created (2026-12-13); CI green on Ubuntu
  (3.11–3.13), macOS, Windows; gitleaks clean on main.

### Fixed
- CI-found portability bugs: doctor root normalisation (macOS
  `/var`→`/private/var`), UTF-8 stdout on Windows cp1252 consoles,
  OpenCode plugin python-binary override, gitleaks PR permission.
- OpenCode integration upgraded to VERIFIED (real `opencode run` MCP
  tool call + adapter receipt, 2026-12-13).

### Provenance note
- Everything in the first public alpha (see 0.1.0a1). This changelog starts
  with the OSS edition; the private kit lineage (v1.2.0, SQLite schema v1–v3)
  is documented in `docs/audit/architecture.md`.

## [0.1.0a2] — 2026-12-13

Supersedes the GitHub-only 0.1.0a1 release (package code identical;
only the release workflow changed: checksums file no longer leaks into
the PyPI upload artifact). First version intended for PyPI.

## [0.1.0a1] — 2026-12-13 (GitHub Release only; superseded by 0.1.0a2)

First open-source alpha of the OSS edition. Based on the private Project
Bridge kit (engine v1.2.0 lineage), repackaged as an installable Python
package with a clean history.

### Added
- Installable package (`project-bridge`) with `bridge` CLI: `init`,
  `integrate`, `uninstall`, `status`, `context`, `doctor`, `tasks`, `claim`,
  `release`, `agents`, `handoffs`, `handoff`, `export`, `mcp`, `call`,
  `version`. `--json` output and documented exit codes (0/1/2).
- SQLite schema **v4**: agent ids are no longer constrained by DB CHECK
  enums — known agents (`codex`, `opencode`, `agy`, `claude-code`,
  `gemini-cli`) plus custom slugs are validated in Python. Automatic
  migration from v1–v3 databases with pre-migration backup; verified against
  a database created by the private v1.2.0 engine.
- `agent_registry` (CLI `bridge agents` + MCP tool): evidence-based agent
  states (available / seen / active / busy / blocked / unknown).
- `bridge export`: bounded, versioned JSON export of the coordination ledger.
- MCP stdio server (16 tools) with protocol negotiation: legacy revisions
  2024-11-05 → 2025-11-25 plus modern `server/discover` (2026-07-28).
- Integrations: Codex (MCP + hooks), OpenCode (MCP + V2 plugin), Claude Code
  (project `.mcp.json`), Gemini CLI (`.gemini/settings.json`), Antigravity
  (AGY hooks + plugin-MCP). See `docs/integrations.md` for per-client status.
- `bridge doctor`: evidence-based diagnostics separating configuration
  validity, backend probes, CLI discovery, and observed real client
  operations (receipts with ≤24 h freshness and config-hash binding).
- Installer with dry-run, backups (`.agent-coordination-backup-*`), marker
  blocks, and incremental JSON config merges; kit-copy mode (`--kit`) for
  offline use without PyPI.
- Reproducible benchmark script (`benchmarks/bench.py`) and terminal demo
  (`examples/two_agent_handoff.py`).

### Changed (vs private kit)
- Auto-generated `project.id` on init (doctor no longer warns about legacy
  identity for new projects).
- Doctor reports explicitly disabled agents as PASS ("disabled by project
  config") instead of FAIL.
- OpenCode plugin template now calls `adapter.py` and snapshots its own
  source hash (integrity: stale loaded copies cannot certify themselves).
  The kit template previously called `bridge.py auto-record` directly and
  produced no adapter receipts.
- Test suites adapted to run from a clean checkout (they previously assumed
  an installed layout inside the repo under test).

### Security
- No runtime dependencies (stdlib only). Secret-shaped input redaction,
  path-traversal and symlink-aware scope validation, payload size caps,
  atomic claims (`BEGIN IMMEDIATE`), lease TTLs, dedup event IDs.
- CI: bandit, pip-audit, CodeQL, Dependabot. See `docs/security/`.

[Unreleased]: https://github.com/iaduartec/project-bridge-oss/compare/v0.1.0a1...HEAD
