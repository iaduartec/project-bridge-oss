# Agent integrations

Status labels: **VERIFIED** = exercised with the real client;
**EXPERIMENTAL** = implemented, partially verified; **PLANNED**;
**UNSUPPORTED**. Evidence dated 2026-12-13 — see
`docs/research/compatibility-matrix.md` for the full matrix.

## Compatibility tiers

- **Tier 1 — verified and supported:** OpenCode (package and kit modes)
  and Codex (MCP + hooks). Real-client evidence in each section below;
  regressions are release-blocking.
- **Tier 2 — experimental, known limitations:** Claude Code, Gemini CLI
  and Antigravity (AGY). Configuration is implemented and backend-probed,
  but live verification is currently blocked by login/quota in the test
  environment (open verification issues #5 and #7). Tier 2 blockers do
  not block releases.
- **Tier 3 — generic MCP:** any other MCP client using `bridge mcp`
  (stdio). Verified generically by protocol tests and by connecting
  real clients (e.g. OpenClaw's `mcp probe` lists all 16 tools) without
  a Project Bridge-specific adapter. Note some clients reject
  `PYTHONPATH`-style environment injection for stdio servers (OpenClaw
  blocks it for startup safety): point them at a real `bridge`
  executable from the intended installation instead.

Private predecessor note: the pre-OSS private kit (engine 1.2.x, kit
copies under `.agents/project-bridge/`) shares the SQLite format and
may coexist on a machine with the OSS package; they are selected per
project by its configuration and keep separate state per project root.
The network tool also named `bridge` (iproute2, `/usr/sbin/bridge` on
Linux) is unrelated.

All integrations converge on one entry point: `bridge mcp` (stdio MCP
server) plus optional lifecycle hooks. Agent identity is a slug
(`codex`, `opencode`, `agy`, `claude-code`, `gemini-cli`, or any custom
`[a-z][a-z0-9_-]{0,29}`).

See the [real cross-client review](live-handoff.md) for command paths, approvals and receipts.

## OpenAI Codex — live MCP and hooks verified

Setup: `bridge init --agents codex` writes a managed block to
`.codex/config.toml` (`[mcp_servers.project-bridge]`, command `bridge`)
and `.codex/hooks.json`. Hooks route through the lifecycle adapter
(so they mint `start`/`stop` receipts): SessionStart (including
`compact`/`fork`) injects compact status, Stop records a snapshot, and a
synchronous SessionEnd hook closes the final snapshot. In package mode
hook commands invoke the committed `.agents/scripts/bridge-launch.py`,
which resolves the installation pinned in the gitignored
`.agents/config/local.json` (same contract as OpenCode package mode) —
refresh it by re-running init after reinstalling Bridge. In kit mode
hooks call the copied adapter directly. `commandWindows` variants use
`py -3` with the same entry points (native-Windows Codex hooks are not
yet verified against a real Windows client).

**Trust requirement:** Codex only loads project `.codex/config.toml` for
trusted projects. Run Codex in the repo once and accept the trust prompt
(or set trust in your user config). Until trusted, `codex mcp get
project-bridge` reports "not found" and doctor's `codex.discovery` FAILs —
that is Codex's security model working as designed, not a Bridge bug.
Hooks separately require review/trust in `/hooks` (bound to the exact
hook definition hash); untrusted hooks are skipped, including under
`codex exec`. Changing hook definitions (e.g. upgrading) requires
re-review. Bridge never bypasses or pre-approves this trust.

Verified 2026-12-13 (Codex CLI 0.177.4): with a temporary CODEX_HOME
trusting the scratch project, `codex mcp get project-bridge --json`
returned the enabled stdio server exactly as configured. Real `codex
exec` sessions in an isolated installation with a decoy older `bridge`
first on PATH: hook receipts minted by the pinned installation while the
MCP receipt carried the decoy version — doctor credited `start`/`stop`,
left `mcp.operation` UNVERIFIED, did not promote the configuration, and
explained the divergence with `codex.install-consistency` WARN. With the
PATH aligned to the chosen installation, doctor reached 14 PASS
(discovery, MCP operation, start/stop operations). Hook execution was
exercised in the temporary home with Codex's documented non-interactive
automation flags; interactive `/hooks` approval remains a human step.

## OpenCode — live MCP and plugin, verified in both install modes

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
- Verified 2026-12-13 with OpenCode 2.5.1 against an isolated install
  whose interpreter is invisible to the system `python3`, with a decoy
  older `bridge` first on the service PATH: package mode and kit mode
  each reached doctor 14 PASS — configuration, backend probe, MCP and
  plugin loaded in the daemon, MCP operation and idle closure receipts,
  all minted by the chosen installation's version. Sessions used a
  private standalone server or a throwaway `serve` port; the shared
  service was not restarted. Note `opencode run` alone may exit before
  the `session.idle` closure receipt; a persistent server/session is
  needed for that layer.
- Doctor's `opencode.mcp.loaded`/`plugin.loaded` checks need a running
  OpenCode daemon serving that exact project; without one they FAIL
  for unavailable or inactive components. The first doctor query after
  opening a project can race the daemon's asynchronous load; re-running
  doctor reflects the loaded state.

Targets OpenCode V2. `opencode-project` wrapper exists in
kit mode for synchronous CLI closures.

### Per-machine resolution (package mode)

The shared `opencode.json` entry
stays `["bridge", "mcp"]` so the versioned config is identical on every
machine. When you run `bridge init --agents opencode` (or
`bridge integrate opencode`), Bridge additionally writes two **gitignored**
local files recording the installation that ran the init:

- `.agents/config/local.json` — `python_executable` and `pythonpath`
  (the directory containing the `project_bridge` package).
- `.opencode/opencode.json` — a same-named MCP server entry pinning that
  interpreter (`<python> -m project_bridge.cli mcp` with `PYTHONPATH` set).
  Per OpenCode precedence this replaces the shared entry on this machine.

The plugin resolves the adapter in this order: `PROJECT_BRIDGE_ADAPTER`
override → kit adapter file (kit mode) → `PROJECT_BRIDGE_PYTHON` → the
local config above → `python3 -m project_bridge.adapter`. This makes
uv/pipx-isolated installs work even when the OpenCode service's PATH has
no `bridge` (or a different one) and the system `python3` cannot import
`project_bridge`. Plugin and MCP then run the same chosen installation;
doctor probes the effective (local-override) command and only credits
receipts whose Bridge version matches.

Lifecycle of the local files:

- **Created** by `bridge init` / `bridge integrate opencode` in package
  mode (never in `--kit` mode, whose copied engine is self-contained).
- **Refreshed** by re-running either command — do this after reinstalling
  or moving Bridge (e.g. `uv tool upgrade`, switching between uv/pipx/pip)
  and on any new machine that clones the project. Re-running also updates
  a pristine older plugin template; a locally edited plugin is reported
  as a conflict and left untouched for manual review.
- **When missing** (fresh clone before re-running init): both plugin and
  MCP fall back to the pre-existing PATH behaviour (`bridge` / `python3`).
  System-wide pip installs keep working; isolated installs need the
  re-run above. Doctor reports the effective command it probed.

Both files are covered by the managed `.gitignore` block. If a local file
was already tracked before upgrading, untrack it (`git rm --cached`) so
machine-specific absolute paths are never committed. A global/system
OpenCode config defining the same server name still wins under OpenCode's
own precedence rules; remove such an entry if the project pin is not
taking effect.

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

## Human-only verification steps (grouped)

These are the only steps that require the project owner; everything else
is automated. Estimated total: under 10 minutes.

1. **Codex hooks trust (2 min, interactive):** in a Bridge-initialised
   repo run `codex`, accept the project trust prompt if shown, open
   `/hooks`, and trust the three Project Bridge hooks (SessionStart,
   Stop, SessionEnd). Then run one normal Codex turn and
   `bridge doctor` — `codex.start.operation`/`codex.stop.operation`
   should report PASS.
2. **Windows-native Codex hooks (3 min, Windows):** install with
   `uv tool install --prerelease allow project-bridge-oss`, run
   `bridge init --agents codex,opencode` in a test repo, repeat step 1,
   and confirm the same doctor lines. This validates `commandWindows`.
3. **Claude Code login (only if you want Tier 1 for Claude):** run
   `claude` once and complete `/login`, approve the project `.mcp.json`
   server when prompted, ask it to call `project_status`, then
   `bridge doctor` (closes verification issue #5).
4. **Gemini CLI auth (only if you want Tier 1 for Gemini):** set an auth
   method in `~/.gemini/settings.json` per Gemini's docs, trust the
   folder, call `project_status`, then `bridge doctor` (closes #7).
   Note the product transition to Antigravity CLI for many users; the
   AGY integration above is the forward path.

Nothing here may be bypassed by Bridge itself: trust and authentication
prompts are the clients' security models working as designed.
