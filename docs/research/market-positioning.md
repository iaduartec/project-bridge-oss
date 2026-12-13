# Market positioning

**Date:** 2026-12-13 · Companion to `competitive-analysis.md` (sources there).

## Position

> **Project Bridge — shared context, task coordination and structured
> handoffs for developers who run several AI coding agents on one repo.**
> Local-first, offline-capable, provider-agnostic, zero runtime
> dependencies. Git stays authoritative.

Tagline: **One project. Multiple agents. Shared context.**

## Who it is for (evidence-based segments)

1. Developers already using 2+ agents and switching by cost/availability
   (e.g. Codex for implementation, OpenCode for open-model runs, Claude
   Code for review) — the exact population whose tools each start blind.
2. Small teams / OSS maintainers who let contributors' agents (and their
   own) share one repo without overwriting each other.
3. MCP client/server developers who need a deterministic coordination
   substrate instead of another prompt to "please check what changed".

Explicitly **not** for: single-agent users (AGENTS.md suffices), teams
wanting a hosted multi-agent platform, or anyone needing prompts/transcripts
archived (Bridge stores metadata only, by design).

## Differentiation (vs alternatives)

- vs **AGENTS.md / memory-bank files**: enforced, atomic, expiring claims
  and typed handoffs instead of conventions an agent may or may not follow.
- vs **Claude Agent Teams**: cross-vendor (experimental single-vendor today).
- vs **Beads**: stdlib Python + local SQLite, no Dolt/Go stack, no sync
  service required; MCP-first rather than CLI-first.
- vs **in-agent subagents** (all vendors): coordination *between*
  independently started agents/sessions, not parent→child delegation.
- vs **doing nothing**: measured local costs are ~2–12 ms per operation and
  ~0.5 KB compact context (see `benchmarks/bench.py`, 2026-12-13 run);
  no savings claims are made beyond reproducible local numbers.

## Messaging rules (derived from our own principles)

- Never claim compatibility without real-client verification
  (VERIFIED / EXPERIMENTAL / PLANNED labels; see `docs/integrations.md`).
- Never publish adoption metrics we cannot measure (no telemetry exists).
- Never imply endorsement by OpenAI/Anthropic/Google/OpenCode projects.

## Naming risk

PyPI `project-bridge` was unoccupied on 2026-12-13 (404 on PyPI JSON/simple
APIs — see `naming-review.md`), but exact GitHub repo names `project-bridge`
exist under other owners, one with a near-identical premise
(github.com/AlwynCodes/project-bridge). Mitigation: ship as PyPI
`project-bridge` + repo `iaduartec/project-bridge-oss`, disambiguate in the
first README paragraph (done), and secure both names before public launch.

## SEO / discoverability keywords (only where true today)

AI coding agent coordination · multi-agent coding · shared agent context ·
AI coding agent handoff · Codex MCP server · OpenCode integration ·
Claude Code interoperability · local-first AI developer tool.
(See `docs/research/compatibility-matrix.md` for the verified subset.)
