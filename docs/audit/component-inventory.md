# Component inventory & classification

**Date:** 2026-12-13. Classification of every component of the private kit
(`iaduartec/project-bridge` @ `6039a77`) for the OSS transition.

Legend: **REUSE** · **REFACTOR** · **PRIVATE** (exclude) · **OBSOLETE** ·
**UNSAFE** (fix before any reuse) · **VALIDATE** (keep, needs evidence).

| Component | Class | Disposition in OSS edition |
| --- | --- | --- |
| `bridge.py` engine (claims, handoffs, ledger, status) | REUSE + minor REFACTOR | Copied to `src/project_bridge/bridge.py`. Refactors: agent registry/slug validation, schema v4, binary map, `agent_registry()` + `export_project()`, package-aware version. Behaviour preserved; 57-check suite green. |
| `server.py` MCP (15 tools) | REFACTOR | Copied; dual package/kit import; protocol negotiation + `server/discover`; slug patterns instead of agent enums; +`agent_registry` tool (16). |
| `doctor.py` | REUSE + REFACTOR | Copied; dual import; claude-code/gemini-cli checks; binary map; disabled-agent semantics changed FAIL→PASS-not-checked (noted). |
| `adapter.py` | REUSE + REFACTOR | Copied; root resolution works in package mode (kit path OR repo discovery); accepts custom slugs. |
| `bin/project-bridge` installer | REFACTOR (logic reused) | Logic ported to `installer.py` (init/integrate/uninstall, dry-run, Claude/Gemini mergers). Original script not shipped; kit mode reproduces its outputs. |
| `lib/scripts/*` (bash wrappers) | REUSE (kit mode only) | Shipped as package data templates for `--kit` mode; package mode uses the `bridge` console script. POSIX-only (documented). |
| `lib/templates/agents_md_block.md` | REUSE | Package data; used by init in both modes. |
| `lib/templates/gitignore_block.txt` | REUSE | Package data. |
| `lib/templates/bridge.json` | REFACTOR | Template updated: 5 agents; `init` generates `project.id` (was absent → doctor WARN) instead of using the static template. |
| `lib/templates/codex_mcp.toml`, `codex_hooks.json` | REUSE (kit) / REGENERATED (package) | Kit templates unchanged; package mode generates `bridge`-command equivalents. |
| `lib/templates/opencode_mcp.json` | REUSE | V2 shape retained; package mode generates equivalent JSON (command array `["bridge","mcp"]`). |
| `lib/templates/opencode_plugin.ts` | **UNSAFE→FIXED** | Called `bridge.py auto-record` directly: no adapter receipts, no stale-source guard — contradicting `test_adapter.py`/doctor evidence model. Rewritten to drive `adapter.py` (`plugin`/`idle`) with load-time source-hash snapshot. |
| `lib/templates/agents_hooks.json` (AGY) | REUSE (kit) / REGENERATED (package) | As Codex. |
| `lib/templates/plugin/{plugin.json,mcp_config.json}` | REFACTOR | `plugin.json` name aligned to slug `project-bridge` (template said "Project Bridge"; installed projects/tests expected the slug). |
| `test_bridge.py` (57 checks) | REUSE + adapt | Imports → package; tools count 15→16; schema assertions version-parameterised. |
| `test_protocol.py` (16) | REUSE + adapt | Spawn paths → package modules. |
| `test_doctor.py` (13) | REFACTOR | Fixture staging via installer (was: copytree of an installed repo). Disabled-agent expectation updated to new semantics. |
| `test_adapter.py` (6) | REFACTOR | Fixture staging via installer kit mode. |
| `test_agy.py` | REFACTOR | Stages a kit-installed `mission-bridge` workspace instead of assuming repo layout. |
| `test_coordination_e2e.py` (20 checks) | REFACTOR | Server path → package; hook-config repo staged via installer. |
| `VERSION` (1.2.0) | OBSOLETE in OSS | Version now single-sourced in `pyproject.toml`; kit mode synthesises VERSION from package version. |
| README (private) | PRIVATE | Contains Oracle/WSL procedure, `/srv/apps/...` paths, Mission-Bridge provenance. Rewritten fresh for OSS (EN+ES). |
| References to Oracle / `/srv/apps` / `Mission-Bridge` / Duartec infra | PRIVATE | Excluded (grep-verified; see `security.md`). Test fixture name `mission-bridge` in test_agy was a *staging* name — retained only as an explicit temp-workspace name in OSS test, with no provenance meaning. |
| `.agents/state/*.sqlite` runtime data | PRIVATE | Never in either repo (.gitignore in both). |
| AGY project binding (`~/.gemini/config/projects`) | REUSE | Public Antigravity mechanism; kept in engine (`ensure_agy_binding`). |

No component required deletion for safety beyond the plugin template fix;
no third-party code was found (stdlib-only; templates are original).
