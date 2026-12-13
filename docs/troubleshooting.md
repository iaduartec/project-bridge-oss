# Troubleshooting

Start with `bridge doctor`. It separates storage/config health, per-agent
configuration, MCP backend probes, CLI discovery, and observed real-client
operations — most issues identify themselves there. Its output contains no
secrets and is safe to paste into issues.

## "bridge: command not found"

The console script isn't on PATH. Reinstall (`uv tool install .` /
`pipx install .`), or use kit mode (`bridge init --kit` from a source
checkout) which needs only `python3`.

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

## Still stuck?

Open a bug issue with: `bridge version`, `bridge doctor` output, client +
version, install mode (package/kit), and minimal reproduction (no secrets,
no private paths — replace them with placeholders).
