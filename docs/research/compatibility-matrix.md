# Compatibility matrix

**Date:** 2026-12-13. Labels: **VERIFIED** = exercised with the real client
in this environment (versions noted); **EXPERIMENTAL** = implemented with
partial/backend verification; **PLANNED** = config documented, not verified;
**UNSUPPORTED** = known incompatibility.

| Client | Channel | Status | Evidence (2026-12-13, this machine) |
| --- | --- | --- | --- |
| OpenAI Codex `codex-cli 0.177.4` | MCP `.codex/config.toml` + hooks | Discovery + backend only; live tool-call BLOCKED by account quota | `CODEX_HOME=<temp with trusted project> codex mcp get project-bridge --json` returns enabled stdio server matching config exactly. Without project trust, Codex ignores project config (`codex mcp get` → not found) — doctor reports this honestly. 2026-12-13 live `codex exec` attempt: session started correctly with trusted scratch project, then the account usage limit refused the model call before any tool ran. Retry when quota resets; doctor operation receipts will confirm. |
| OpenCode `v2.5.1` | MCP `opencode.json` (V2 `mcp.servers`) + V2 plugin | **VERIFIED** (tool call) | 2026-12-13: `opencode run` in a scratch Bridge repo called `project_status` successfully (returned project_id + pending count) and minted an `opencode/mcp` adapter receipt observed in the DB. Daemon `loaded` checks and idle-closure receipts still require a daemon-served session (doctor reports them distinctly). Plugin adapter behaviour also covered by `tests/test_adapter.py`. |
| Claude Code `2.1.321` | MCP project `.mcp.json` | EXPERIMENTAL; live run BLOCKED (not logged in) | `claude mcp get project-bridge` → "Scope: Project config (.mcp.json), ⏸ Pending approval". Approval requires interactive workspace trust by design (Claude Code security model). 2026-12-13: `claude -p` in this environment returns "Not logged in" — no Claude session exists here to approve or call tools with. Doctor backend probe PASS; discovery UNVERIFIED. |
| Gemini CLI `0.64.0` | MCP `.gemini/settings.json` | EXPERIMENTAL; live run BLOCKED (no auth) | `gemini mcp list` shows `project-bridge` but "disabled because this folder is untrusted" (official `--skip-trust` exists for sessions). 2026-12-13: `gemini -p` refuses: no auth method configured in this environment. Doctor backend probe PASS. Note transition: Gemini CLI replaced by Antigravity CLI for unpaid/Google One users (2026-06-18 banner). |
| Antigravity CLI `agy 1.5.30` | Workspace MCP + hooks + plugin | EXPERIMENTAL; binding VERIFIED, live run BLOCKED (quota) | `bridge agy-ensure-binding` created the workspace binding for a scratch repo (2026-12-13, mechanism verified, cleaned up after). `agy --print` then hit account quota (429 RESOURCE_EXHAUSTED, resets ~166h) before any tool call. Kit-mode fixtures verified by `tests/test_agy.py` + e2e hook tests. |
| Generic MCP clients | `bridge mcp` stdio | Protocol tests only | Protocol tests (`tests/test_protocol.py`) + e2e over real JSON-RPC (`tests/test_coordination_e2e.py`, 20 checks). Legacy negotiation 2024-11-05→2025-11-25; modern `server/discover` (2026-07-28) implemented. |
| Custom agents (any slug) | CLI/MCP handoffs + claims | VERIFIED (engine-level) | `tests/test_package.py`: custom slug handoff lifecycle without code changes. |

## Platforms

| Platform | Status | Notes |
| --- | --- | --- |
| Linux x86_64 | VERIFIED | Dev + test environment (Python 3.12/3.14 locally; CI 3.11–3.13). |
| Linux ARM64 | PLANNED | Pure-Python stdlib design; no arch-specific code. Verify in CI. |
| Windows | VERIFIED (core/MCP, CI) | CI windows job green 2026-12-13. Native Python paths verified; POSIX-only pieces (kit bash launcher, `sh -c` hook probes, e2e hook section) skip explicitly on win32 — documented in tests. UTF-8 stdout handling fixed for cp1252 consoles. |
| macOS | VERIFIED (CI) | CI macos job green 2026-12-13 (after resolving `/var`→`/private/var` path normalisation in doctor). |
| WSL | WSL2 local tests | Source demos, package and kit backend checks on Linux x86_64. Separate from native Windows. |

## Python versions

≥ 3.11 required (`tomllib`, `X | Y` annotations, `importlib.resources`).
Verified locally on 3.12 (uv venv) and 3.14 (system); CI covers 3.11–3.13.
