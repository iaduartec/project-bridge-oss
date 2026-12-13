# Compatibility matrix

**Date:** 2026-12-13. Labels: **VERIFIED** = exercised with the real client
in this environment (versions noted); **EXPERIMENTAL** = implemented with
partial/backend verification; **PLANNED** = config documented, not verified;
**UNSUPPORTED** = known incompatibility.

| Client | Channel | Status | Evidence (2026-12-13, this machine) |
| --- | --- | --- | --- |
| Codex CLI 0.177.4 | MCP and hooks | VERIFIED (aligned PATH: doctor 14 PASS; divergent PATH: hooks credited, MCP not, with install-consistency WARN) | Real `codex exec` sessions in an isolated temp CODEX_HOME (2026-12-13): discovery, MCP call, SessionStart/Stop hook receipts and closure under interactive-trust exemption flags in the temp home only. Untrusted hooks are skipped by design; `/hooks` approval is a human step. See [integrations](../integrations.md#openai-codex--live-mcp-and-hooks-verified). |
| OpenCode 2.5.1 | MCP and V2 plugin | VERIFIED, package and kit modes (doctor 14 PASS each, isolated installs) | Real standalone/`serve` sessions 2026-12-13 with a decoy older `bridge` first on the service PATH: chosen-installation receipts for MCP, plugin boot and idle closure in both modes. See [integrations](../integrations.md#opencode--live-mcp-and-plugin-verified-in-both-install-modes). Earlier live review: [live-handoff](../live-handoff.md). |
| Claude Code `2.1.321` | MCP project `.mcp.json` | EXPERIMENTAL; live run BLOCKED (not logged in) | `claude mcp get project-bridge` → "Scope: Project config (.mcp.json), ⏸ Pending approval". Approval requires interactive workspace trust by design (Claude Code security model). 2026-12-13: `claude -p` in this environment returns "Not logged in" — no Claude session exists here to approve or call tools with. Doctor backend probe PASS; discovery UNVERIFIED. |
| Gemini CLI `0.64.0` | MCP `.gemini/settings.json` | EXPERIMENTAL; live run BLOCKED (no auth) | `gemini mcp list` shows `project-bridge` but "disabled because this folder is untrusted" (official `--skip-trust` exists for sessions). 2026-12-13: `gemini -p` refuses: no auth method configured in this environment. Doctor backend probe PASS. Note transition: Gemini CLI replaced by Antigravity CLI for unpaid/Google One users (2026-06-18 banner). |
| Antigravity CLI `agy 1.5.30` | Workspace MCP + hooks + plugin | EXPERIMENTAL; binding VERIFIED, live run BLOCKED (quota) | `bridge agy-ensure-binding` created the workspace binding for a scratch repo (2026-12-13, mechanism verified, cleaned up after). `agy --print` then hit account quota (429 RESOURCE_EXHAUSTED, resets ~166h) before any tool call. Kit-mode fixtures verified by `tests/test_agy.py` + e2e hook tests. |
| Python MCP SDK 2.3.0 | stdio | Live SDK call, no model | Local a5 wheel on WSL2 negotiated 2026-07-28, listed 16 tools and returned the expected project ID from `project_status`. |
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
