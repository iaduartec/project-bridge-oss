# Agent integrations

Status labels: **VERIFIED** = exercised with the real client;
**EXPERIMENTAL** = implemented, partially verified; **PLANNED**;
**UNSUPPORTED**. Evidence dated 2026-12-13 — see
`docs/research/compatibility-matrix.md` for the full matrix.

All integrations converge on one entry point: `bridge mcp` (stdio MCP
server) plus optional lifecycle hooks. Agent identity is a slug
(`codex`, `opencode`, `agy`, `claude-code`, `gemini-cli`, or any custom
`[a-z][a-z0-9_-]{0,29}`).

See the [real cross-client review](live-handoff.md) for command paths, approvals and receipts.

## OpenAI Codex — live MCP, hooks pending

Setup: `bridge init --agents codex` writes a managed block to
`.codex/config.toml` (`[mcp_servers.project-bridge]`, command `bridge`)
and `.codex/hooks.json` (SessionStart → `bridge context`, Stop →
`bridge auto-record`).

**Trust requirement:** Codex only loads project `.codex/config.toml` for
trusted projects. Run Codex in the repo once and accept the trust prompt
(or set trust in your user config). Until trusted, `codex mcp get
project-bridge` reports "not found" and doctor's `codex.discovery` FAILs —
that is Codex's security model working as designed, not a Bridge bug.
Hooks also require `/hooks` trust inside Codex.

Verified 2026-12-13: with a temporary CODEX_HOME trusting the scratch
project, `codex mcp get project-bridge --json` returned the enabled stdio
server exactly as configured.

## OpenCode — live MCP, plugin loading unresolved

Setup: `bridge init --agents opencode` merges `mcp.servers.project-bridge`
(V2 shape) into `opencode.json` and installs `.opencode/plugins/project-bridge.ts`.

- MCP: command `["bridge", "mcp"]`, env agent `opencode`. OpenCode probes
  MCP 2026-07-28 then falls back to legacy initialize; Bridge answers both
  (`server/discover` + negotiated legacy ≤2025-11-25).
- Plugin: on setup it records an adapter receipt; on `session.idle` /
  execution-success it snapshots git state via the adapter. The plugin
  snapshots its own source hash at load — if the file changes on disk, the
  adapter refuses to credit the stale copy.
- Verified 2026-12-13: `opencode run` in a Bridge-initialised repo called
  `project_status` through this MCP server and minted an `opencode/mcp`
  adapter receipt (doctor operation evidence).
- Doctor's `opencode.mcp.loaded`/`plugin.loaded` checks need a running
  OpenCode daemon serving that exact project; without one they FAIL
  for unavailable or inactive components. MCP loaded in the review fixture, but the plugin check failed.

Targets OpenCode V2. In package mode the plugin runs
`python3 -m project_bridge.adapter`. If uv or pipx isolated the package,
set `PROJECT_BRIDGE_PYTHON` for OpenCode to the Python executable in that
tool environment. Check with `"$PROJECT_BRIDGE_PYTHON" -c "import project_bridge.adapter"`.
 `opencode-project` wrapper exists in
kit mode for synchronous CLI closures.

## Claude Code — EXPERIMENTAL

Setup: `bridge init --agents claude-code` merges `mcpServers.project-bridge`
into project-root `.mcp.json` (the documented project-scope file).

**Approval gate:** Claude Code starts project `.mcp.json` servers as
"Pending approval" until you run `claude` interactively and approve the
workspace — a cloned repo cannot approve its own servers. Verified
2026-12-13: `claude mcp get project-bridge` shows the project-scope entry
with status "⏸ Pending approval". After approval, tool calls mint doctor
operation receipts under agent slug `claude-code`.

Claude Code sets `CLAUDE_PROJECT_DIR` for spawned servers; Bridge resolves
the repo root from cwd/git/env as usual.

## Gemini CLI — EXPERIMENTAL

Setup: `bridge init --agents gemini-cli` merges `mcpServers.project-bridge`
into `.gemini/settings.json` and sets `context.fileName` to `AGENTS.md`
when unset (documented way to share instruction files).

**Folder trust:** Gemini CLI suppresses MCP servers in untrusted folders.
Verified 2026-12-13: `gemini mcp list` shows `project-bridge` but disabled
with "this folder is untrusted" until you trust the folder
(`gemini` trust flow / `/trust`). Note the product transition: Gemini CLI
was replaced by Antigravity CLI for unpaid/Google One users on
2026-06-18 per current docs — prefer the AGY integration below for new
setups; the Gemini config remains correct for existing installs.

## Antigravity (AGY) — EXPERIMENTAL

Setup: `bridge init --agents agy` writes `.agents/mcp_config.json`
(workspace MCP), `.agents/hooks.json` (PreInvocation injects compact
status; Stop records a snapshot and emits `{}` per AGY's hook contract),
and `.agents/plugins/project-bridge/` manifests.

AGY only loads workspace customizations for *bound* projects.
`bridge agy-ensure-binding` (or the kit launcher
`.agents/scripts/agy-project`) creates/updates the binding in
`~/.gemini/config/projects/` (override: `AGY_PROJECTS_DIR`). Kit-mode
fixtures verified by tests; a bound interactive session is required for
doctor operation receipts.

## Generic MCP clients — protocol tests

For clients using this configuration format, try the following entry.

```json
{ "mcpServers": { "project-bridge": {
  "command": "bridge", "args": ["mcp"],
  "env": { "PROJECT_BRIDGE_AGENT": "my-agent" } } } }
```

16 tools: `project_status`, `recent_changes`, `record_change`,
`claim_task`, `release_task`, `active_tasks`, `get_tasks`, `update_task`,
`get_decisions`, `record_decision`, `request_handoff`, `get_handoffs`,
`accept_handoff`, `complete_handoff`, `cancel_handoff`, `agent_registry`.
Set `PROJECT_BRIDGE_ROOT` if your client launches servers outside the
repo cwd. Bridge supports
[legacy initialization](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
and [per-request versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
with `server/discover`. Modern calls need both
`io.modelcontextprotocol/protocolVersion` and an object-valued
`io.modelcontextprotocol/clientCapabilities` in `params._meta`.
See [required metadata](https://modelcontextprotocol.io/specification/2026-07-28/basic#meta).
Protocol tests do not certify every client.

## Windows notes

Core CLI/MCP are native Python. Snippets using `sh -c "...$(git rev-parse
--show-toplevel)..."` (kit-mode templates) require WSL or Git Bash; the
package MCP command avoids the shell. Some hooks and doctor syntax checks
still use POSIX shell commands. CI exercises core Python paths separately
from real-client workflows. WSL runs Linux tools, not native Windows tools.

## Reporting verification

Ran a real client flow? Open an issue with client version + the relevant
`bridge doctor` lines. VERIFIED upgrades happen only with that evidence.
