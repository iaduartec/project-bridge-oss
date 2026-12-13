# FAQ

**Is Project Bridge another agent?**
No. It never calls a model, never spawns agents, and never edits code. It
is the deterministic coordination layer *between* agents you already run.

**Does it replace Git?**
No — Git remains the source of truth for code, branches, and merges.
Bridge references git revisions in its records but stores only
coordination metadata.

**Does it need accounts, API keys, or the cloud?**
No. Local SQLite file, stdlib-only Python, works fully offline.

**What data does it store?**
Bounded summaries you/agent record (changes, decisions, handoffs, claims),
sanitized for secret-shaped values. Never file contents, prompts, or chat
transcripts. See `docs/security/privacy.md`.

**Which agents are supported?**
Codex, OpenCode, Claude Code, Gemini CLI, Antigravity (AGY), any generic
MCP client, and arbitrary custom slugs for claims/handoffs. See the
verified/experimental breakdown in `docs/integrations.md` — we label
honestly and `bridge doctor` shows what's actually verified on your
machine.

**How is this different from AGENTS.md or memory banks?**
Those are static text every agent reads. Bridge adds enforced mechanics:
atomic claims with expiry and conflict detection, a typed handoff state
machine, deduplication, and a compact status budget — things plain files
can't guarantee between independently started agents.

**Different from Claude Agent Teams / Beads?**
Agent Teams is Claude-only and session-scoped. Beads is a heavier
Go/Dolt issue tracker with a sync model. Bridge is vendor-neutral,
single-file SQLite, MCP-first, and deliberately minimal.

**What if two agents claim the same files anyway?**
Claims are advisory: Bridge surfaces the conflict immediately, but Git
still arbitrates actual edits. Bridge's job is making collisions visible
*before* they happen, not physically preventing them.

**Does my existing (pre-OSS) Bridge data carry over?**
Yes. The DB format is compatible; schema v1–v3 auto-migrates to v4 with a
backup. Kit-installed projects keep working unchanged.

**How big is the overhead?**
Local benchmarks (reproducible via `benchmarks/bench.py`): single-digit
milliseconds per operation, ~0.5 KB compact context by default. We don't
publish savings percentages — measure on your machine.

**License / cost?**
MIT, free. No telemetry exists to sell you anything with.
