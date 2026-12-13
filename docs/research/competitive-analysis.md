# Competitive analysis — multi-agent coding coordination

**Date:** 2026-12-13 · **Method:** official docs/repos fetched directly
(developers.openai.com, opencode.ai, code.claude.com, geminicli.com,
docs.cline.bot, aider.chat, docs.github.com, modelcontextprotocol.io,
agentclientprotocol.com). Claims below are sourced; the "gap" column is
analysis, labelled as such.

## Executive summary

Compare by the job to be done. Bridge focuses on a shared checkout,
expiring claims and a review that survives a client restart. There are
direct alternatives and complementary workflows.

| Project | Overlap | Practical next step |
| --- | --- | --- |
| [MCP Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail_rust) | MCP messaging, file reservations and agent identities | Evaluate mapping a handoff ID to a thread before adding another inbox. |
| [Claude-Mem](https://github.com/thedotmack/claude-mem) | Session memory, compression and retrieval | Keep explicit summaries. Compare retrieval quality and provider-reported usage before adding automated capture. |
| [CCPM](https://github.com/automazeio/ccpm) | Issues and parallel worktrees | Test external issue references. Separate checkouts do not share Bridge SQLite automatically. |
| [Beads](https://github.com/gastownhall/beads) | Task graph, claims, memory and resume | Link task IDs instead of duplicating a dependency graph. |

The [benchmark](../benchmarks.md) shows that a short handoff file can use
less context than Bridge. The [live test](../live-handoff.md) gives stronger
evidence for executable diagnostics and sender-side retrieval than for
adding a cloud service. Demand for cross-worktree synchronization remains
unmeasured.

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
- The [official MCP Registry](https://github.com/modelcontextprotocol/registry) is a metadata catalogue, not an artifact host. It accepts local package and remote server entries through `mcp-publisher`; its preview may change or reset. PyPI is supported, with `mcp-name: <server-name>` in the PyPI README as the ownership marker. [Publishing guide](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/quickstart.mdx) · [package types](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx).
- **Bridge distribution checked 2026-12-13:** [PyPI](https://pypi.org/project/project-bridge-oss/) serves alpha `0.1.0a4`, Python ≥3.11, with provenance attestations. It exposes a `bridge` executable; the MCP stdio entry is `bridge mcp`. The PyPI description does not currently show the required `mcp-name:` marker, so registry ownership validation is not yet satisfied. [Draft manifest and remaining checks](ecosystem.md#official-mcp-registry).
- Discovery directories have different rules. `wong2/awesome-mcp-servers` directs submissions to [mcpservers.org/submit](https://mcpservers.org/submit), not PRs ([source](https://github.com/wong2/awesome-mcp-servers)); `punkpeye/awesome-mcp-servers` accepts PRs for installable public-repository servers ([contribution rules](https://github.com/punkpeye/awesome-mcp-servers/blob/main/CONTRIBUTING.md)). Do not submit a remote-only listing for this local stdio server.
- The Registry's public API lookup for Bridge could not be independently retrieved in this research run; listing status is **unverified**, not confirmed absent. No external submission was made.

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
2. Evaluate the coordination workflow through vendor-neutral claims-with-TTL, typed handoffs,
   compact shared ledger — differentiated from Claude Teams (single-vendor)
   and Beads (heavier external tracker).
3. Track MCP modern revision adoption and the changing client distribution
   surfaces. Gemini CLI's current documentation still describes an active
   extension gallery, so the former migration warning is not evidence that
   its gallery is discontinued.
