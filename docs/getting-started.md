# Getting started

## Prerequisites

- Python ≥ 3.11 (`python3 --version`)
- git (your project must be a git repository)
- Optionally: one or more agent clients — Codex, OpenCode, Claude Code,
  Gemini CLI, or Antigravity (AGY). Bridge works without any of them.

## Install

```bash
# From PyPI (0.1.x are prereleases — --pre required until stable):
uv tool install --pre project-bridge-oss
# or: pipx install project-bridge-oss --pip-args="--pre"   # pipx has no --pre flag
# or: pip install --pre project-bridge-oss

# From this source tree (today):
uv tool install .
# or: pipx install .
```

No runtime dependencies are installed — Project Bridge is stdlib-only.

**Offline alternative (kit mode):** copy this repo anywhere and run
`python3 bin/project-bridge`-equivalent via
`bridge init --kit` from a source checkout (see below) — the engine copies
into your project under `.agents/` and runs with any `python3`, no PyPI
needed.

## Initialise a project

```bash
cd your-git-repo
bridge init --agents codex,opencode,claude-code,gemini-cli
```

`init` is safe to re-run: it never overwrites your `bridge.json`, SQLite
state, or existing config content. It merges incrementally (marker blocks
in `AGENTS.md`/`.gitignore`/`.codex/config.toml`, key merges in JSON
configs) and backs up touched files to `.agent-coordination-backup-*/`.
Use `--dry-run` to preview, `--agents` to choose integrations (default:
codex,opencode), `--kit` for offline copy mode.

Verify:

```bash
bridge status     # compact shared context
bridge doctor     # configured vs actually-verified, per agent
```

## First coordination cycle

```bash
# Agent A claims work so others see the conflict boundary
bridge claim "fix-auth-refresh" --agent codex --session-id my-session-1 --scope src/auth.py

# Agent B checks before editing
bridge tasks
bridge agents      # who's active / busy / blocked (evidence-based)

# Hand off with structure, not a chat replay (usually done via MCP tools)
bridge call request_handoff '{"to_agent":"claude-code","type":"review","task":"fix-auth-refresh","title":"Review auth fix","summary":"Refresh-token rotation; tests in tests/auth/. Watch clock-skew edges.","scope":["src/auth.py"]}'
bridge handoffs --agent claude-code
```

In real sessions your agents call the same operations as MCP tools
(`claim_task`, `record_change`, `request_handoff`, …). Run the runnable
demo for the full loop: `python3 examples/two_agent_handoff.py`.

## Uninstall

```bash
bridge uninstall                 # remove configs/blocks; state kept
bridge uninstall --agent codex   # only one integration
bridge uninstall --purge-state   # also delete .agents/state/ (SQLite)
bridge uninstall --dry-run       # preview
```

## Configuration

`.agents/config/bridge.json` (created by init, never overwritten):

```json
{
  "schema_version": 1,
  "project": { "id": "my-repo-ab12cd34", "name": "my-repo" },
  "agents": { "codex": { "enabled": true }, "opencode": { "enabled": true },
              "agy": { "enabled": false }, "claude-code": { "enabled": true },
              "gemini-cli": { "enabled": true } },
  "bridge": {
    "status_max_bytes": 2048,
    "claim_ttl_seconds": 14400,
    "recent_changes_default_limit": 5,
    "handoff_default_limit": 5
  }
}
```

Disabled agents are skipped by doctor (PASS "disabled by project config").
Custom agent slugs need no config entry to join handoffs/claims.

Next: [integrations](integrations.md) · [troubleshooting](troubleshooting.md) · [architecture](architecture.md)
