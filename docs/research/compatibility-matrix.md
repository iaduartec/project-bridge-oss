# Compatibility matrix

**Date:** 2026-12-13. Labels: **VERIFIED** = exercised with the real client
in this environment (versions noted); **EXPERIMENTAL** = implemented with
partial/backend verification; **PLANNED** = config documented, not verified;
**UNSUPPORTED** = known incompatibility.

| Client | Channel | Status | Evidence (2026-12-13, this machine) |
| --- | --- | --- | --- |
| Codex CLI 0.177.4 | MCP and hooks | VERIFIED (Linux + Windows native hooks; MCP tool call PASS on 0.1.0a6, quota-blocked on b1 at last attempt 2026-12-14) | Real `codex exec` sessions in isolated temp CODEX_HOME: discovery, SessionStart/Stop hook receipts (Linux and Windows native, incl. `commandWindows` executed by the real Windows client) under documented automation flags in the temp home only; MCP tool call completed on a6 and is quota-blocked on b1 (account limit until 03:11 CET 2026-12-14). Untrusted hooks are skipped by design; interactive `/hooks` approval remains a human step. See [integrations](../integrations.md#openai-codex--live-mcp-and-hooks-verified). |
| OpenCode 2.5.1 | MCP and V2 plugin | VERIFIED, package and kit modes (doctor 14 PASS each, isolated installs) | Real standalone/`serve` sessions 2026-12-13 with a decoy older `bridge` first on the service PATH: chosen-installation receipts for MCP, plugin boot and idle closure in both modes. See [integrations](../integrations.md#opencode--live-mcp-and-plugin-verified-in-both-install-modes). Earlier live review: [live-handoff](../live-handoff.md). |
| Claude Code `2.1.321` | MCP project `.mcp.json` | EXPERIMENTAL; live run BLOCKED (not logged in) | `claude mcp get project-bridge` → "Scope: Project config (.mcp.json), ⏸ Pending approval". Approval requires interactive workspace trust by design (Claude Code security model). 2026-12-13: `claude -p` in this environment returns "Not logged in" — no Claude session exists here to approve or call tools with. Doctor backend probe PASS; discovery UNVERIFIED. |
| Gemini CLI `0.64.0` | MCP `.gemini/settings.json` | EXPERIMENTAL; live run BLOCKED (no auth) | `gemini mcp list` shows `project-bridge` but "disabled because this folder is untrusted" (official `--skip-trust` exists for sessions). 2026-12-13: `gemini -p` refuses: no auth method configured in this environment. Doctor backend probe PASS. Note transition: Gemini CLI replaced by Antigravity CLI for unpaid/Google One users (2026-06-18 banner). |
| Antigravity CLI `agy 1.5.30` | Workspace MCP + hooks + plugin | EXPERIMENTAL; binding VERIFIED, live run BLOCKED (quota) | `bridge agy-ensure-binding` created the workspace binding for a scratch repo (2026-12-13, mechanism verified, cleaned up after). `agy --print` then hit account quota (429 RESOURCE_EXHAUSTED, resets ~166h) before any tool call. Kit-mode fixtures verified by `tests/test_agy.py` + e2e hook tests. |
| Python MCP SDK 2.3.0 | stdio | Live SDK call, no model | Local a5 wheel on WSL2 negotiated 2026-07-28, listed 16 tools and returned the expected project ID from `project_status`. |
| Generic MCP clients | `bridge mcp` stdio | Tier 3: protocol tests + real-client generic connections | Protocol tests (`tests/test_protocol.py`) + e2e over real JSON-RPC (`tests/test_coordination_e2e.py`, 20 checks). Legacy negotiation 2024-11-05→2025-11-25; modern `server/discover` (2026-07-28) implemented. OpenClaw 2026.12.4 (isolated profile): `mcp add` live-check saved, `mcp probe` listed all 16 tools, `mcp doctor` ok — with a real `bridge` executable (OpenClaw blocks `PYTHONPATH` injection for stdio safety). No Bridge-specific OpenClaw adapter exists or is needed. |
| Tier policy | — | Tier 1: Codex, OpenCode (verified). Tier 2: Claude Code, Gemini CLI, AGY (experimental; auth/quota-blocked live verification, issues #5/#7). Tier 3: generic MCP above. | See [tiers](../integrations.md#compatibility-tiers). Tier 2 blockers do not block releases. |
| Custom agents (any slug) | CLI/MCP handoffs + claims | VERIFIED (engine-level) | `tests/test_package.py`: custom slug handoff lifecycle without code changes. |

## Platforms

| Platform | Status | Notes |
| --- | --- | --- |
| Linux x86_64 | VERIFIED | Dev + test environment (Python 3.12/3.14 locally; CI 3.11–3.13). |
| Linux ARM64 | VERIFIED (CI) | Native GitHub-hosted `ubuntu-24.04-arm` job (Python 3.12) runs the full `test` matrix suites — `tests/test_bridge.py`, the `unittest` suites (`test_protocol`, `test_doctor`, `test_adapter`, `test_package`), `tests/test_agy.py`, the `test_coordination_e2e.py` end-to-end suite, and the benchmark smoke. The job asserts `RUNNER_ARCH=ARM64`, `uname -m = aarch64` and `platform.machine()` before installing, so a mislabelled x64 runner fails instead of passing silently. No QEMU/emulation and no self-hosted/Oracle resources are used. Note: the `ubuntu-24-arm` label used up to 0.1.0a6 is not a supported GitHub-hosted runner label (supported arm64 labels are `ubuntu-24.04-arm`, `ubuntu-22.04-arm`, `ubuntu-26.04-arm`); jobs queued under it never started. Earlier manual aarch64 verification (2026-12-13, Oracle host, Python 3.14) remains historical record only. |
| Windows | VERIFIED (core/MCP, CI + native isolated install) | CI windows jobs (3.12/3.14) green. Additionally: isolated `uv tool` install of 0.1.0a7 into a throwaway Windows tool dir, validated natively (init, doctor `--offline`, live MCP `project_status`) 2026-12-13 — this caught a doctor false-FAIL when no POSIX `sh` exists to syntax-check hooks, fixed without changing POSIX behavior. POSIX-only pieces (kit bash launcher) still skip on win32 — documented in tests. The generated `commandWindows` hook string was also executed mechanically under native PowerShell (adapter receipt minted, 0.1.0b1); loading it through a real Windows Codex client remains unverified (see human steps). UTF-8 stdout handling fixed for cp1252 consoles. |
| macOS | VERIFIED (CI) | CI macos job green 2026-12-13 (after resolving `/var`→`/private/var` path normalisation in doctor). |
| WSL | WSL2 local tests | Source demos, package and kit backend checks on Linux x86_64. Separate from native Windows. |

## Python versions

≥ 3.11 required (`tomllib`, `X | Y` annotations, `importlib.resources`).
Verified locally on 3.12 (uv venv) and 3.14 (system + Oracle ARM64);
CI covers 3.11–3.14 on Linux and 3.12/3.14 on Windows.
