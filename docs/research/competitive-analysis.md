# Competitive analysis — multi-agent coding coordination

**Date:** 2026-12-13 · **Method:** official docs/repos fetched directly
(developers.openai.com, opencode.ai, code.claude.com, geminicli.com,
docs.cline.bot, aider.chat, docs.github.com, modelcontextprotocol.io,
agentclientprotocol.com). Claims below are sourced; the "gap" column is
analysis, labelled as such.

## Executive summary

Solved everywhere: static instruction files, within-vendor subagent
delegation, MCP as transport. **Not solved by any listed agent:** a
vendor-neutral, same-repo coordination layer between independently started
agents — TTL task claims with conflict detection, structured cross-agent
handoffs, compact shared status, change/decision ledger — with Git as
source of truth. Closest precedents: Claude Code Agent Teams (Claude-only)
and Beads (external Dolt-based issue graph).

## Per-tool findings

### OpenAI Codex
- `AGENTS.md` chain (global → repo → cwd), 32 KiB default cap.
  https://developers.openai.com/codex/agent-configuration/agents-md
- Subagents return summaries to the parent thread; docs warn parallel
  write-heavy work conflicts. .../agent-configuration/subagents
- Memories: local generated files off by default, explicitly not team
  guidance. .../customization/memories
- MCP in `~/.codex/config.toml` or trusted-project `.codex/config.toml`.
  .../extend/mcp
- **Gap:** no cross-vendor claims, handoffs, or shared ledger.

### OpenCode
- `AGENTS.md` instructions; Markdown agents/subagents per session.
  https://opencode.ai/docs/instructions/ · /docs/agents/
- MCP (V2 `mcp.servers` in `opencode.jsonc`); probes MCP 2026-07-28, falls
  back to legacy `initialize`. https://opencode.ai/docs/mcp-servers/
- `opencode acp` (Agent Client Protocol).
- **Gap:** parent→child delegation inside one session only.

### Claude Code
- `CLAUDE.md` hierarchy + AGENTS.md reading (v2.1.277+); per-repo machine
  local auto-memory. https://code.claude.com/docs/en/memory
- Subagents with isolated context. /docs/en/sub-agents
- **Agent Teams (experimental, opt-in):** lead + teammates, shared task
  list with dependencies, self-claim with file locking, per-agent mailbox
  JSON. /docs/en/agent-teams — **Claude-only, one team per session, led by
  the main session.** Claims/handoffs "solved" only inside Claude Code.

### Gemini CLI → Antigravity CLI
- `GEMINI.md` hierarchy; `context.fileName` can point at `AGENTS.md`.
- Subagents cannot call other subagents; remote via A2A.
  https://geminicli.com/docs/core/subagents/
- **Verified 2026-12-13:** current Gemini CLI docs carry a banner that
  Gemini CLI "was replaced by Antigravity CLI on June 18th, 2026" for
  unpaid/Google One users. https://geminicli.com/docs/tools/mcp-server/
- **Gap + transition risk:** internal delegation only; product migration
  must be tracked (Antigravity/AGY is a first-class Bridge integration).

### Cline / Roo Code
- Cline Memory Bank: structured Markdown conventions, works with any agent
  that reads files. https://docs.cline.bot/best-practices/memory-bank
- Roo Orchestrator/Boomerang: subtasks pass context down, summaries up.
- **Gap:** files-by-convention / single-extension modes; no atomic claims,
  TTL, enforced handoff schema.

### Aider
- Conventions read via `/read` / `.aider.conf.yml`. Single-agent pairing.
  https://aider.chat/docs/usage/conventions.html · **Gap:** no coordination.

### GitHub Copilot coding agent
- `.github/copilot-instructions.md`, `*.instructions.md`, AGENTS.md
  (nearest wins); cloud-agent MCP via repository settings (tools only).
  https://docs.github.com/en/copilot/customizing-copilot/adding-custom-instructions-for-github-copilot
- **Gap:** cloud/PR-centric single agent; no local same-repo protocol.

### OpenClaw (identifiable from github.com/openclaw/openclaw)
- Personal assistant across chat channels; swappable model harnesses;
  `openclaw acp` bridge. Not a same-repo task-claim protocol.

### Beads (gastownhall/beads) — adjacent precedent
- "Distributed graph issue tracker for AI agents" on Dolt: atomic
  `bd update --claim`, `bd prime` context injection, `bd remember`,
  `bd setup codex|claude|…` installs guidance. https://github.com/gastownhall/beads
- Closest external precedent for claims+shared memory, but Go/Dolt-based
  and issue-tracker-shaped (syncs via Dolt remotes). Project Bridge's
  stdlib-SQLite, MCP-first, local-only, Git-authoritative niche differs.

### MCP ecosystem
- Official MCP Registry + GitHub MCP Registry (community registries).
  Memory-as-MCP community servers exist (e.g. memory-bank-mcp).

## Standards status (verified 2026-12-13)

- **MCP:** current revision **2026-07-28** (succeeds 2025-11-25); modern
  clients drop the `initialize` handshake (`server/discover` + per-request
  `_meta`). Compatibility matrix: modern client + legacy server **fails**;
  dual-era client (OpenCode, Claude Code) falls back to legacy. A server
  declaring only 2024-11-05 will likely work with dual-era clients but is not
  guaranteed. **Bridge response:** negotiate legacy ≤2025-11-25 + implement
  `server/discover`; deterministic tools/list order.
  https://modelcontextprotocol.io/specification/2026-07-28/basic/lifecycle
- **AGENTS.md:** open format, nearest-wins, stewarded by the Agentic AI
  Foundation (Linux Foundation). https://agents.md/
- **ACP:** editor↔agent decoupling (JSON-RPC stdio; directory includes
  Gemini, OpenCode, Copilot CLI, OpenClaw; adapters for Codex/Claude).
  https://agentclientprotocol.com/ — complementary to Bridge (shared state
  *behind* whichever agent the editor runs), not a substitute.
- **A2A / ARD / MCP extensions:** none defines cross-agent task claims or
  handoffs for a shared local repo.

## Conclusions

1. Ride the solved standards: AGENTS.md (static), MCP stdio (transport),
   native per-client config files (wiring).
2. Sell the unsolved layer: vendor-neutral claims-with-TTL, typed handoffs,
   compact shared ledger — differentiated from Claude Teams (single-vendor)
   and Beads (heavier external tracker).
3. Track two moving targets: MCP modern revision adoption, and the
   Gemini CLI → Antigravity migration.
