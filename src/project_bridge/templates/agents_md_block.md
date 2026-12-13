# >>> project-bridge >>>
## Multi-Agent Coordination (Project Bridge)

This project may be modified by Codex, OpenCode and Antigravity (AGY).

Git and the working tree are the authoritative source of code state.

Before starting implementation:

1. Read AGENTS.md.
2. Query Project Bridge (`project_status`, then `recent_changes` if needed).
3. Review recent relevant changes.
4. Inspect git status and relevant diffs.
5. Check whether another agent has claimed the same task (`active_tasks` / `claim_task`).
6. Never overwrite unrelated or uncommitted changes.

Before making substantial modifications:

- claim the task or affected scope when appropriate (`claim_task`).

After meaningful work:

- run relevant verification;
- record the change in Project Bridge (`record_change`);
- include affected files;
- include technical decisions;
- include verification performed;
- include unresolved issues;
- include the recommended next action.

Project Bridge contains coordination metadata. It does not replace Git.

Shared layout lives under `.agents/` (hooks, skills, scripts, bridge source).
Runtime state is gitignored under `.agents/state/`; durable project config is
`.agents/config/bridge.json`. Local launchers: `.agents/scripts/bridge` (status,
doctor, mcp) and `.agents/scripts/agy-project` (binds AGY to this repo).

# <<< project-bridge <<<
