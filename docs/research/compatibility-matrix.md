# Compatibility matrix

**Date:** 2026-12-13. Labels: **VERIFIED** = exercised with the real client
in this environment (versions noted); **EXPERIMENTAL** = implemented with
partial/backend verification; **PLANNED** = config documented, not verified;
**UNSUPPORTED** = known incompatibility.

| Client | Channel | Status | Evidence (2026-12-13, this machine) |
| --- | --- | --- | --- |
| OpenAI Codex `codex-cli 0.177.4` | MCP `.codex/config.toml` + hooks | **VERIFIED** (discovery + backend) | `CODEX_HOME=<temp with trusted project> codex mcp get project-bridge --json` returns enabled stdio server matching config exactly. Without project trust, Codex ignores project config (`codex mcp get` → not found) — doctor reports this honestly. Real tool-call operation remains UNVERIFIED until a trusted interactive session runs it. |
| OpenCode `v2.5.1` | MCP `opencode.json` (V2 `mcp.servers`) + V2 plugin | EXPERIMENTAL | Doctor backend probe (initialize/list/project_status against configured command) PASS. Daemon-loaded checks FAIL without a running daemon for the project (expected, reported as FAIL by doctor). Plugin adapter behaviour covered by `tests/test_adapter.py` (Node, simulated events). |
| Claude Code `2.1.321` | MCP project `.mcp.json` | EXPERIMENTAL | `claude mcp get project-bridge` → "Scope: Project config (.mcp.json), ⏸ Pending approval". Approval requires interactive workspace trust by design (Claude Code security model). Doctor backend probe PASS; discovery UNVERIFIED. |
| Gemini CLI `0.64.0` | MCP `.gemini/settings.json` | EXPERIMENTAL | `gemini mcp list` shows `project-bridge` but "disabled because this folder is untrusted". Doctor backend probe PASS. Note transition: Gemini CLI replaced by Antigravity CLI for unpaid/Google One users (2026-06-18 banner). |
| Antigravity CLI `agy 1.5.30` | Workspace MCP + hooks + plugin | EXPERIMENTAL | Kit-mode fixtures verified by `tests/test_agy.py` + e2e hook tests (AGY PreInvocation injectSteps, Stop {}). Full real-client operation receipts require a bound AGY workspace session. |
| Generic MCP clients | `bridge mcp` stdio | **VERIFIED** | Protocol tests (`tests/test_protocol.py`, 16 tests) + e2e over real JSON-RPC (`tests/test_coordination_e2e.py`, 20 checks). Legacy negotiation 2024-11-05→2025-11-25; modern `server/discover` (2026-07-28) implemented. |
| Custom agents (any slug) | CLI/MCP handoffs + claims | VERIFIED (engine-level) | `tests/test_package.py`: custom slug handoff lifecycle without code changes. |

## Platforms

| Platform | Status | Notes |
| --- | --- | --- |
| Linux x86_64 | VERIFIED | Dev + test environment (Python 3.12/3.14 locally; CI 3.11–3.13). |
| Linux ARM64 | PLANNED | Pure-Python stdlib design; no arch-specific code. Verify in CI. |
| Windows | EXPERIMENTAL | Core/MCP are native Python; `sh -c` hook snippets need WSL/Git Bash. CI windows job is non-blocking until validated. |
| macOS | EXPERIMENTAL | Pure-Python; CI macos job non-blocking initially. |
| WSL | VERIFIED-equivalent | Same Linux code paths; the private kit ran this way. |

## Python versions

≥ 3.11 required (`tomllib`, `X | Y` annotations, `importlib.resources`).
Verified locally on 3.12 (uv venv) and 3.14 (system); CI covers 3.11–3.13.
