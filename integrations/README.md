# Integrations — human reference

`bridge init` / `bridge integrate <agent>` generate and maintain these
files for you. This directory documents the same wiring for manual setups,
audits, and client-specific quirks. Status labels and evidence:
[`docs/integrations.md`](../docs/integrations.md).

## Common entry point

```bash
bridge mcp   # MCP stdio server (16 tools)
```

Env: `PROJECT_BRIDGE_ROOT` (repo root override), `PROJECT_BRIDGE_AGENT`
(your slug: codex/opencode/claude-code/gemini-cli/agy/custom).

## Codex (`.codex/config.toml`)

```toml
[mcp_servers.project-bridge]
command = "bridge"
args = ["mcp"]
env = { PROJECT_BRIDGE_AGENT = "codex" }
```

Plus `.codex/hooks.json`: SessionStart → `bridge context`, Stop →
`bridge auto-record`. Requires the project to be **trusted** by Codex.

## OpenCode (`opencode.json`, V2)

```json
{ "mcp": { "servers": { "project-bridge": {
  "type": "local", "command": ["bridge", "mcp"],
  "environment": { "PROJECT_BRIDGE_AGENT": "opencode" } } } } }
```

Plus `.opencode/plugins/project-bridge.ts` (idle snapshot + receipts).
Requires OpenCode ≥ 2.

In package mode `bridge init` also writes gitignored per-machine files
(`.opencode/opencode.json` override + `.agents/config/local.json`) pinning
the interpreter of the installation that ran init, so uv/pipx-isolated
installs work under an OpenCode service with a different PATH. Re-running
init refreshes them; if absent, the `bridge` command above is resolved
via PATH as before. Details: [`docs/integrations.md`](../docs/integrations.md).

## Claude Code (`.mcp.json`, project root)

```json
{ "mcpServers": { "project-bridge": {
  "command": "bridge", "args": ["mcp"],
  "env": { "PROJECT_BRIDGE_AGENT": "claude-code" } } } }
```

First run needs interactive approval (pending-approval state).

## Gemini CLI (`.gemini/settings.json`)

```json
{ "mcpServers": { "project-bridge": {
  "command": "bridge", "args": ["mcp"],
  "env": { "PROJECT_BRIDGE_AGENT": "gemini-cli" }, "trust": false } },
  "context": { "fileName": "AGENTS.md" } }
```

Requires folder trust (`gemini mcp list` will show it disabled until
trusted). Prefer the Antigravity integration for new setups.

## Antigravity / AGY (`.agents/`)

- `.agents/mcp_config.json`: workspace MCP server (`bridge mcp`, agent `agy`)
- `.agents/hooks.json`: PreInvocation (inject compact status), Stop (snapshot)
- `.agents/plugins/project-bridge/`: plugin manifests
- Project must be **bound**: `bridge agy-ensure-binding`

## Kit mode (offline)

`bridge init --kit` copies the engine to `.agents/project-bridge/` and
wrappers to `.agents/scripts/`. Kit templates then reference
`.agents/scripts/bridge mcp` (via `sh -c` + git toplevel) instead of the
`bridge` console script. Same DB/config formats.
