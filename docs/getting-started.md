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
