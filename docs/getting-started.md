# Getting started

You need Git and Python 3.11 or newer. With a trusted copy of the source,
run `python3 examples/two_agent_handoff.py` from its root. The demo creates
a temporary repository, requests a review, completes it, releases the claim
and removes the repository. No client or credentials required.

## Install the package

Choose one command. The first two allow prereleases from PyPI. The third
builds the current checkout and may fetch build tools.

```bash
uv tool install --prerelease allow project-bridge-oss
pipx install project-bridge-oss --pip-args="--pre"
uv tool install .
```

Check `bridge --help` in a new terminal. In a trusted Git working tree with
an initial commit, preview a single integration before applying it.

```bash
bridge init --agents codex --dry-run
bridge init --agents codex
bridge status
bridge doctor --offline
```

Use a comma-separated list for multiple integrations. The default is
`codex,opencode`. Re-running init enables selected clients and updates
managed files. It does not disable previously enabled clients. Inspect
`git status` and `git diff`, including new files. Review any conflicts.
Existing files may have copies in `.agent-coordination-backup-*/` with
a manifest and rollback instructions. Keep these private.

OpenCode package mode also writes two gitignored per-machine files
(`.opencode/opencode.json` and `.agents/config/local.json`) pinning the
Bridge installation that ran init — see
[per-machine resolution](integrations.md#per-machine-resolution-package-mode).
Re-run `bridge init --agents opencode` after reinstalling or moving
Bridge, and on each new machine that clones the project, to refresh them.
Upgrading an existing project: upgrade Bridge, then re-run init; a
pristine plugin template updates automatically, an edited one is left as
a reported conflict for review. For Codex, also re-run
`bridge init --agents codex` so hooks use the lifecycle adapter, then
re-review the changed hooks in Codex's `/hooks` (trust is bound to the
exact hook definition). Your tasks, handoffs, config and SQLite ledger
are preserved across upgrades; re-init only refreshes managed files.

Bridge releases are prereleases (0.1.0aN): pass the prerelease flag to
your installer, exactly as for the initial install:

```bash
uv tool upgrade --prerelease allow project-bridge-oss   # uv
pipx upgrade project-bridge-oss --pip-args="--pre"      # pipx
pip install --pre --upgrade project-bridge-oss          # pip
```

If you originally installed a pinned version with uv
(`uv tool install 'project-bridge-oss==0.1.0a5'`), uv keeps that pin and
plain `uv tool upgrade` will refuse to move; reinstall the latest with
`uv tool install --force --prerelease allow 'project-bridge-oss@latest'`
instead. The documented install commands above are unpinned, so the
plain upgrade form applies.

Then refresh the managed integrations and check the result:

```bash
bridge init --agents opencode,codex
bridge doctor
```

`bridge init` is idempotent: it backs up changed files to
`.agent-coordination-backup-*/`, updates pristine managed templates
(OpenCode plugin, Codex hooks), and leaves edited files as conflicts for
manual review. It never rewrites `.agents/config/bridge.json` identity
or the SQLite ledger, and no schema migration destroys existing data.

Security note for upgrades from before 0.1.0a7: databases created by
older versions may be world-readable (mode 0644 on POSIX). Upgrading to
0.1.0a7 tightens the ledger, its WAL/SHM sidecars, migration backups and
new exports/backups to owner-only (0600; state directory 0700) the next
time any Bridge command opens the project — no manual step required.
If you cannot upgrade immediately, `chmod 600
.agents/state/project-bridge.sqlite*` achieves the same locally. This
is a hardening fix; no exposure incident is known. On Windows,
permissions follow the user-profile ACLs instead (no POSIX modes).

## Transferring state between machines

Three different operations, do not confuse them:

- `bridge export` — informational, bounded JSON snapshot (50 entries per
  category). Not restorable; use it for reports and audits.
- `bridge backup --out <file>` — **restorable** snapshot: the full SQLite
  ledger plus a manifest (project id, schema, bridge version, SHA-256).
  Owner-only on POSIX; treat it like the state it contains.
- Live sync between machines — **none**. There is no daemon, central
  database or automatic replication, by design.

To move coordination state to a clone on another machine (WSL, Oracle,
Windows): clone the repo (committed `.agents/config/bridge.json` carries
the same `project.id` everywhere), run the same Bridge version's
`bridge init` for your agents there, stop Bridge clients, then
`bridge restore <backup.zip>`. Restore validates the manifest, project
id and checksum, integrity-checks the database, and refuses to overwrite
a non-empty ledger unless you pass `--force`. Restoring the same backup
twice yields the same state (idempotent). Older-schema backups migrate
through the normal path on next open; backups from a newer schema than
the installed Bridge are refused.

## Offline kit from a source copy

Bring the complete source tree to the machine first. Use Bash, sh, Git
and Python 3.11+ on Linux, WSL or macOS. From the **source root**, set
`target` to an existing trusted Git checkout with an initial commit.
No installed `bridge`, build backend or network access is required.

```bash
target="/absolute/path/to/your-repo"
PYTHONPATH="$PWD/src" python3 -m project_bridge.cli init "$target" --kit --agents codex --dry-run
PYTHONPATH="$PWD/src" python3 -m project_bridge.cli init "$target" --kit --agents codex
(
  cd "$target" || exit 1
  .agents/scripts/bridge status
  .agents/scripts/bridge doctor --offline
)
```

Kit mode copies the engine and launchers under `.agents/`. It shares the
package's SQLite format but exposes fewer CLI commands. Repeat the source
init with `--kit` to update it or add clients. Plain `bridge integrate`
writes package commands. In the published 0.1.0a3 wheel Claude Code and
Gemini CLI still require the installed command even in kit mode. Use the
updated source copy for those two launchers. Prefer package mode on native
Windows. See [platform limits](integrations.md#windows-notes).

## Check a real client

1. Inspect generated commands and hooks. Live `bridge doctor` runs configured
   programs. Offline checks skip them but still access Git, validate shell
   syntax where relevant and open the database, which can run migrations.
2. Follow the [client instructions](integrations.md) for a project you trust.
   Ask the client to call `project_status` and compare the project ID with
   `bridge status`.
3. Run `bridge doctor` again. Configuration describes files, discovery means
   the client recognizes them, and loaded checks query runtime state where
   available. A backend probe runs the server directly. Look for each
   `.operation` receipt separately, including hooks. Receipts expire after
   24 hours and depend on matching versions and configuration. They are
   local observations, not authenticated proof of identity.
4. `UNVERIFIED` means evidence is pending. With `--strict` this returns 2
   unless a failure already returns 1. A disabled integration is skipped.

For a scripted CLI cycle use `bash examples/demo.sh` from the source root
with the matching package on PATH. It uses a temporary repository.

## Undo setup

Preview `bridge uninstall --dry-run`, then use `bridge uninstall --agent codex`
for one integration or `bridge uninstall` for all. From the offline source
root use `PYTHONPATH="$PWD/src" python3 -m project_bridge.cli uninstall "$target" --dry-run`
and remove `--dry-run` after review. Inspect remaining files and restore
only the intended changes. The source version leaves modified standalone
hooks and plugins as conflicts for manual review. Ignore rules remain for
backups and state. The ledger stays by default. On 0.1.0a3, back up your
configuration separately before uninstalling. That release can remove
shared markers when removing a single client. See
[privacy and retention](security/privacy.md) before sharing or deleting it.
