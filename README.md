# Project Bridge

**Switch agents. Keep context. Continue working.**

[Español](https://github.com/iaduartec/project-bridge-oss/blob/main/README.es.md) · [PyPI](https://pypi.org/project/project-bridge-oss/) · [Documentation](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/index.md) · [MIT](https://github.com/iaduartec/project-bridge-oss/blob/main/LICENSE)

**Switch coding agents in the same Git checkout without copying a chat transcript.** Project Bridge is a local CLI and Model Context Protocol (MCP) server. It gives agents a shared view of work in progress, decisions and review requests. **Alpha** · Python 3.11+ · Git · no Python runtime dependencies.

For example, Codex claims `app.py` and adds a helper. A reviewer using Claude Code can see the pending handoff, inspect the Git diff and record a decision. When Codex resumes, it can read the result. Both agents must participate. A claim expires and can flag overlapping work, but **it cannot block edits or prevent merge conflicts**.

## Try a handoff without an account

Run in a new directory with Git and Python 3.11+ (on Windows use `py -3` if needed). The script uses the source tree directly. It simulates both agents, edits a file in a temporary Git repository and cleans up on exit. No client, API key or package installation is needed.

```bash
git clone https://github.com/iaduartec/project-bridge-oss.git
cd project-bridge-oss
python3 examples/two_agent_handoff.py
```

Output excerpt from the source demo

```text
codex -> claude-code: review requested
claude-code sees 1 pending handoff
claude-code completed review: approved
codex released claim
```

[Watch the CLI demo](https://raw.githubusercontent.com/iaduartec/project-bridge-oss/main/assets/handoff.gif) (19 seconds, simulated agents, selected terminal output) · [Real Codex → OpenCode → Codex review](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/live-handoff.md)

In the live test, OpenCode caught an empty-name bug after the first Codex session closed. A new Codex session retrieved the review and released the claim. The [recovery benchmark](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/benchmarks.md) also shows when a short handoff file is cheaper to read.

## Install the CLI

Choose one command. The published [alpha](https://pypi.org/project/project-bridge-oss/) can lag behind this checkout.

```bash
uv tool install --prerelease allow project-bridge-oss
# Or with pipx
pipx install project-bridge-oss --pip-args="--pre"
# Or from the cloned project-bridge-oss directory
uv tool install .
```

With the source version on PATH, run `bash examples/demo.sh` for the CLI equivalent. See the [offline kit walkthrough](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/getting-started.md) for a setup without PyPI.

## Connect one client

In a trusted Git repository, choose only the clients you use. Replace `codex` with `opencode`, `claude-code`, `gemini-cli` or `agy`. Omitting `--agents` selects Codex and OpenCode. Review the preview before writing project instructions, ignore rules and client configuration.

```bash
bridge init --agents codex --dry-run
bridge init --agents codex
bridge status
bridge doctor --offline
```

Review configured commands before running live `bridge doctor`. It can launch clients and MCP servers. Configuration, client discovery, runtime loading and successful calls are separate checks. Ask the client to call `project_status` and check `bridge doctor` again. A backend probe alone leaves client operation unverified. Disabled clients are skipped.

| Client | Evidence recorded in the [compatibility matrix](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/research/compatibility-matrix.md) |
| --- | --- |
| OpenCode V2 | Live review; MCP and plugin loading plus idle closure verified in package and kit modes (isolated installs included). |
| Codex | Live MCP calls in two sessions with an explicit executable. Hooks pending. |
| Claude Code, Gemini CLI, Antigravity | Experimental. Approval, trust or workspace binding may be needed. |
| Other MCP clients | Stdio protocol tests. Check your client separately. |

[Integration setup](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/integrations.md) · [Troubleshooting](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/troubleshooting.md)

## Data and limits

- Git remains authoritative for code. Bridge stores coordination records in `.agents/state/project-bridge.sqlite`. Separate clones do not share that file automatically.
- The engine needs no cloud service or telemetry. Paths and free text can be sensitive. Keep secrets out of summaries and review what clients send to model providers. SQLite is unencrypted.
- History grows locally. `bridge export` is a bounded snapshot. `bridge uninstall` keeps state by default. Review the [privacy guide](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/security/privacy.md) before sharing or removing data.
- Prefer the package on native Windows. Kit launchers and some hooks require a POSIX shell. See [architecture](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/architecture.md) and [local benchmarks](https://github.com/iaduartec/project-bridge-oss/blob/main/docs/benchmarks.md).

[Security reports](https://github.com/iaduartec/project-bridge-oss/blob/main/SECURITY.md) · [Support](https://github.com/iaduartec/project-bridge-oss/blob/main/SUPPORT.md) · [Contributing](https://github.com/iaduartec/project-bridge-oss/blob/main/CONTRIBUTING.md) · [Roadmap](https://github.com/iaduartec/project-bridge-oss/blob/main/ROADMAP.md) · [Changelog](https://github.com/iaduartec/project-bridge-oss/blob/main/CHANGELOG.md)

<!-- mcp-name: io.github.iaduartec/project-bridge -->
