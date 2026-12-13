# Project Bridge

**Shared context. Coordinated agents. Seamless handoffs.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Status: 0.1.0 alpha](https://img.shields.io/badge/status-0.1.0a1%20alpha-orange.svg)](CHANGELOG.md)

> **One project. Multiple agents. Shared context.**

Project Bridge lets different AI coding agents — Codex, OpenCode, Claude
Code, Gemini CLI / Antigravity, and others — work on the **same** repository
without losing context, duplicating work, or stepping on each other's files.
It is a small, local-first coordination layer: a compact shared status,
atomic task claims with expiry, structured agent-to-agent handoffs, and a
change/decision ledger, stored in one local SQLite file inside your repo.

**Git remains the source of truth for code.** Bridge stores coordination
metadata only — never file contents, prompts, or chat transcripts. No
daemon, no cloud, no API keys, no telemetry, and **zero runtime
dependencies** (Python ≥ 3.11 standard library only).

[Español](README.es.md) · [Docs](docs/getting-started.md) · [Integrations](docs/integrations.md) · [Security](SECURITY.md)

## Why

Static instruction files (`AGENTS.md`, `CLAUDE.md`, …) are solved — every
agent reads them. In-agent subagents are solved — inside one vendor.
Cross-vendor coordination on the same repo is not: when you switch from
Codex to OpenCode (or hand review to Claude Code), each agent starts blind,
re-reads the repo, and may claim the same files. Project Bridge fills that
gap with a vendor-neutral, deterministic layer (no LLM calls of its own):

- **Shared project context** — a compact, byte-budgeted status (branch, HEAD,
  working tree, active claims, recent changes, decisions, pending handoffs)
  any agent can load at session start in ~2 KB instead of re-deriving it.
- **Task coordination** — advisory claims with TTL leases and scope-based
  conflict detection, so two agents don't edit the same files at once.
  Expired claims are recoverable instead of becoming stale locks forever.
- **Agent handoffs** — structured, bounded work items (from→to agent, goal,
  scope, branch/commit, tests, risks, continuation instructions) that let
  work continue across providers without replaying a conversation.
- **Change ledger** — who changed what, which decisions were taken, with
  deduplication IDs and git references; exportable as JSON.
- **Health checks** — `bridge doctor` separates "config looks fine" from
  "the real client actually operated successfully" and tells you which.

## Quickstart

From source (pre-release):

```bash
uv tool install .        # or: pipx install .
# once published to PyPI:  uv tool install project-bridge
```

In your project:

```bash
cd your-repo            # must be a git repo
bridge init --agents codex,opencode,claude-code,gemini-cli
bridge status           # compact shared context
bridge doctor           # what's configured vs actually verified
```

Then start your agents — each reads the shared status via MCP/hooks and
coordinates through Bridge. Full walkthrough:
[`docs/getting-started.md`](docs/getting-started.md), runnable demo:
[`examples/two_agent_handoff.py`](examples/two_agent_handoff.py).

## How it works

```
┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐
│   Codex    │  │  OpenCode  │  │Claude Code │  │ Gemini/AGY │
└─────┬──────┘  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘
      │ MCP tools / hooks / CLI      │               │
      └──────────────┬───────────────┴───────────────┘
                     ▼
          ┌─────────────────────┐        ┌──────────────────┐
          │  Project Bridge      │        │  Git (authority) │
          │  .agents/state/*.    │        │  code, branches, │
          │  sqlite (local only) │        │  commits, merges │
          └─────────────────────┘        └──────────────────┘
```

- Engine: Python stdlib + SQLite (WAL, schema-versioned migrations,
  pre-migration backups). Works fully offline.
- Transport: hand-rolled MCP stdio JSON-RPC server (16 deterministic tools;
  legacy protocol negotiation 2024-11-05 → 2025-11-25, plus modern
  `server/discover` for 2026-07-28 clients).
- Distribution: pip package (`bridge` CLI) **or** kit mode (`bridge init
  --kit`) which copies the engine into `.agents/` for offline/PyPI-free use.
  Both read/write the same database format (schema v4; v1–v3 auto-migrate).

Key CLI commands: `init`, `integrate`, `uninstall`, `status`, `context`,
`doctor`, `tasks`, `claim`, `release`, `agents`, `handoffs`, `handoff`,
`export`, `mcp`, `call`. All support `--json` where it makes sense; exit
codes are 0 (ok), 1 (domain failure), 2 (usage).

## Integrations

| Agent | Integration | Status |
| --- | --- | --- |
| Codex | MCP server + SessionStart/Stop hooks | **VERIFIED** (config discovery with trusted project; backend probe) |
| OpenCode | MCP server (V2 shape) + V2 plugin | **VERIFIED** (real `opencode run` tool call + receipt, 2026-12-13; daemon-loaded checks pending) |
| Claude Code | Project `.mcp.json` MCP server | EXPERIMENTAL (CLI lists it; approval is interactive-first-run) |
| Gemini CLI | `.gemini/settings.json` MCP server | EXPERIMENTAL (folder-trust gated; product transitioning to Antigravity) |
| Antigravity (AGY) | Workspace MCP + hooks + plugin | EXPERIMENTAL (kit-mode verified; see docs) |
| Any MCP client | `bridge mcp` stdio server | VERIFIED (protocol-level tests + real-client probes) |
| Custom agents | slug-based handoffs/claims | Available without code changes |

Detail, caveats, and per-client setup: [`docs/integrations.md`](docs/integrations.md)
and [`integrations/`](integrations/README.md).

## How it compares

| Capability | Project Bridge | AGENTS.md only | Claude Agent Teams | Beads | Cline Memory Bank |
| --- | --- | --- | --- | --- | --- |
| Cross-vendor, same-repo coordination | ✅ | ❌ | ❌ (Claude-only) | ✅ | ❌ (files by convention) |
| Atomic task claims + TTL/conflict detection | ✅ | ❌ | ✅ (internal) | ✅ | ❌ |
| Structured cross-agent handoffs | ✅ | ❌ | mailbox (internal) | issues | ❌ |
| Local-first, offline, no account | ✅ | ✅ | ✅ | partial (Dolt sync model) | ✅ |
| Runtime dependencies | none | n/a | n/a | Go/Dolt stack | n/a |

Sources and caveats: [`docs/research/competitive-analysis.md`](docs/research/competitive-analysis.md).

## Security & privacy

Local-first and metadata-only by design. Inputs are sanitized (secret-shaped
values redacted, size caps), paths are validated against traversal/symlink
escapes, agent-generated content is treated as untrusted data, and the MCP
server exposes no shell or arbitrary-filesystem tools. No telemetry, ever.
Model, privacy notes, and trust boundaries:
[`docs/security/threat-model.md`](docs/security/threat-model.md) ·
[`docs/security/privacy.md`](docs/security/privacy.md) ·
[`SECURITY.md`](SECURITY.md).

## Limitations (honest)

- Claims are **advisory**: Bridge warns about conflicts; Git still resolves
  real conflicts. Nothing physically stops an agent ignoring a claim.
- Single-machine, single-repo scope. No distributed sync (by design).
- The ledger grows with use; retention/compaction is manual today
  (`bridge export` + pruning `.agents/state/`), improved compaction is on
  the roadmap.
- Integration status varies per client (see table) — `bridge doctor` tells
  you exactly what was verified and what wasn't.
- Windows: MCP/CLI paths are native and CI-green; POSIX-only kit pieces
  (bash launcher, `sh -c` hook snippets) skip explicitly on native Windows
  (use WSL/Git Bash or package-mode configs).

## Performance (local numbers, reproducible)

Run `python benchmarks/bench.py` on your machine. On the maintainer's
machine (2026-12-13, isolated temp repo): status ≈ 5.6 ms median,
record_change ≈ 4.4 ms, claim+release ≈ 3.7 ms, full handoff
create+accept+complete ≈ 12.3 ms; compact context 481 bytes of a 2048-byte
budget; SQLite ≈ 156 KB after 100 recorded changes.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Small, deterministic, stdlib-only
changes with tests are the fastest to merge.

## License

MIT — see [`LICENSE`](LICENSE).
