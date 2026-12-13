# Troubleshooting

Start with `bridge doctor --offline`. Review the project's commands before
live probes. Redact paths, identifiers and sensitive output before sharing.

## `bridge` runs the Linux network tool instead (iproute2 collision)

On Linux, `/usr/sbin/bridge` is iproute2's network configuration tool,
not Project Bridge. If a service/client PATH lacks your tools directory
but includes `/usr/sbin`, bare `bridge` resolves to iproute2. Prefer the
collision-free `project-bridge` entry point (installed alongside
`bridge` since 0.1.0b1) in MCP/service configurations, or an absolute
path to the intended executable. `bridge doctor`'s
`install-consistency` warning flags version divergence on PATH;
iproute2 output simply will not parse as Project Bridge at all.

## "bridge: command not found"

Check your tool manager's executable directory on PATH or follow the
[offline source instructions](getting-started.md#offline-kit-from-a-source-copy).

## Codex: hooks do not run / `install-consistency` WARN

Untrusted hooks are skipped silently in non-interactive runs: review and
trust them once via `/hooks` in an interactive Codex session. Changed
hook definitions (e.g. after upgrading Bridge and re-running
`bridge init --agents codex`) need re-review — that prompt is Codex's
trust model working as designed; Bridge never pre-approves hooks.

`codex.install-consistency` WARN means the bare `bridge` command resolves
on PATH to a different Project Bridge version than the doctor you ran.
Receipts still bind each operation to the version that actually ran, so
doctor will not credit a mixed-version integration: align PATH with the
installation that ran `bridge init` (hooks resolve that installation via
`.agents/config/local.json`; the MCP command remains the native `bridge`
executable), or re-run init with the intended installation.

## Codex: `codex.discovery FAIL` / MCP server not found

Codex ignores project `.codex/config.toml` until the project is trusted.
Run `codex` in the repo and accept the trust prompt (or add the project to
your user-level Codex config as trusted), then re-run `bridge doctor`.
Hooks additionally need `/hooks` trust inside Codex.

## Claude Code: server shows "Pending approval"

By design: project `.mcp.json` servers require interactive workspace
approval. Run `claude` in the repo and approve. Bridge cannot (and must
not) approve itself from repo-committed files.

## Gemini CLI: servers "disabled because this folder is untrusted"

Trust the folder via Gemini CLI's trust flow, then re-check
`gemini mcp list`. Note Gemini CLI's transition to Antigravity CLI —
`--agents agy` is the forward path for new setups.

## OpenCode (package mode): plugin `ModuleNotFoundError` / MCP cannot connect

With uv/pipx-isolated installs, OpenCode's service PATH may resolve a
different `bridge` (or none) and its `python3` cannot import
`project_bridge`. Re-run `bridge init --agents opencode` with the Bridge
installation you intend to use; this refreshes the gitignored
`.agents/config/local.json` and `.opencode/opencode.json` pinning that
interpreter for both plugin and MCP (see
[per-machine resolution](integrations.md#per-machine-resolution-package-mode)).
Check with `"$python" -c "import project_bridge.adapter"` using the
`python_executable` recorded in `.agents/config/local.json`. The
`PROJECT_BRIDGE_PYTHON` / `PROJECT_BRIDGE_ADAPTER` environment overrides
still take precedence when set.

## OpenCode: `mcp.loaded` / `plugin.loaded FAIL`

Doctor asks the OpenCode daemon about this exact project. Start OpenCode
in the repo (daemon serving it) and re-run doctor. Backend probe PASS +
loaded FAIL means config is fine but no daemon has loaded it yet.

## AGY: hooks/MCP not loading

AGY loads workspace customizations only for bound projects. Run
`bridge agy-ensure-binding` (or launch via `.agents/scripts/agy-project`
in kit mode), then start AGY in the project and do one real tool call —
doctor receipts need an actual operation within 24 h.

## Doctor shows UNVERIFIED operation rows

Nothing is broken: no fresh receipt from the real client yet. Receipts are
minted by successful non-probe tool calls/hooks with matching config hash.
Do the real smoke (one `project_status` via the client), then re-run.
Note `--strict` exits 2 while UNVERIFIED rows remain.

## Doctor/storage FAILs

- `storage.ignore FAIL`: `.agents/state/` isn't gitignored in this repo.
  Re-run `bridge init` (it manages the .gitignore block) or add it manually.
- SQLite errors / corruption: doctor runs `quick_check`. Restore from the
  newest `project-bridge.sqlite.pre-v<N>.bak` beside the DB, or
  `bridge export` what you can and reinitialise. Migrations always keep a
  pre-migration backup.
- "stable session_id is required": pass `session_id` on claim/release/
  update calls (MCP clients usually supply it from their environment;
  CLI: `--session-id`).

## MCP client connects but tools fail / wrong project

Check what root the server resolved: `project_status` returns `root` and
`project_id`. Set `PROJECT_BRIDGE_ROOT` in the client config env if the
client launches servers outside the repo. DBs are per-repo
(`.agents/state/`), so a wrong root means a different (or fresh) ledger.

## Windows: hooks/MCP via `sh -c` fail

Kit-mode templates use POSIX shell. Use package-mode configs
(`command: "bridge"`) on native Windows, or run agents under WSL/Git Bash.
Core CLI/MCP need no shell.

## Supervision by external tooling (read-only)

Infrastructure tooling can supervise a Bridge project without any
daemon, credentials or write access, using only these public surfaces:

- `bridge doctor --offline --json` — config/storage validity and counts;
  exit 0/1/2 per the documented contract.
- `bridge export` — bounded, versioned JSON snapshot of the ledger
  (tasks, handoffs, decisions; capped at 50 per category, not a backup).
- The SQLite ledger at `.agents/state/project-bridge.sqlite`, opened
  read-only: `sqlite3 "file:.agents/state/project-bridge.sqlite?mode=ro"`.
  Receipt rows are local consistency evidence, not authenticated proof;
  treat exported summaries as potentially sensitive (keep the state
  directory private; on POSIX the DB file is owner-only, mode 0600).

The public project has no dependency on any particular infrastructure;
keep private endpoints, credentials and Hub configuration outside this
repository and outside Bridge's own configuration files.

## Still stuck?

Open a bug issue with: `bridge version`, `bridge doctor` output, client +
version, install mode (package/kit), and minimal reproduction (no secrets,
no private paths — replace them with placeholders).
