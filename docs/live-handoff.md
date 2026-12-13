# A review across three real agent sessions

On 2026-12-13 in WSL2, Codex CLI 0.177.4 requested a review, OpenCode
2.5.1 completed it and a fresh Codex session retrieved the result. The
fixture was synthetic. The clients, models, MCP calls and file read were real.
The first Codex process exited before OpenCode started. No chat transcript
was passed to the next client. This was a review task, not a code edit.

## Reproduce in a disposable checkout

Install Bridge and sign in to the two clients using your own authorized
accounts. Review your provider's data policy. This example needs no private
code. Use a new directory with Git and a POSIX shell.

```bash
git init -q bridge-review
cd bridge-review
printf 'def greet(name):\n    return f"Hello {name}!"\n' > greet.py
git add greet.py
git -c user.email=demo@example.invalid -c user.name=Demo -c commit.gpgsign=false commit -qm initial
bridge init --agents codex,opencode
bridge doctor --offline
command -v bridge
bridge version
```

Review all project commands. Check the actual executable in both clients.
In this test Codex needed an explicit command and interactive approval.
A noninteractive attempt was cancelled. Use the reviewed absolute path for
this session if the project command is unavailable.

```bash
codex --sandbox read-only -c "mcp_servers.project-bridge.command='$(command -v bridge)'" \
  -c 'mcp_servers.project-bridge.args=["mcp"]' \
  -c 'mcp_servers.project-bridge.env={PROJECT_BRIDGE_AGENT="codex"}'
```

1. Ask Codex to use only Bridge MCP, call `project_status`, claim
   `review-greeting` on `greet.py` with session ID `cx-demo` and send a
   review to `opencode` asking about empty names. Approve only those calls.
   Note the handoff ID and exit.
2. In OpenCode ask it to discover the pending review with `project_status`
   and `get_handoffs`, accept it, read the scoped file and complete the
   review with findings. In this run the prompt specified `changes_requested`.
   The model supplied the finding. No verdict accuracy is inferred.
3. Start a new Codex process. Ask it to fetch the handoff by ID alone,
   summarize the review and release the original task using its session ID.
   Filtering by recipient `codex` returned zero rows because Codex was the sender.
4. Inspect the result with `bridge handoff H-000001 --agent codex` (substitute
   your ID), `bridge tasks` and live `bridge doctor` in the trusted fixture.
   Close clients, remove temporary trust and discard only the disposable
   checkout when done. Do not share session logs or SQLite databases.

## Observations

Selected local MCP receipts, UTC. No credentials, account names, project IDs,
session logs or absolute paths are included.

| Time | Client and Bridge version | Operation and result |
| --- | --- | --- |
| 10:29:33–10:30:04 | Codex, a4 | Status, claim and request created H-000001 |
| 10:30:21–10:30:42 | OpenCode, a3 | Status, get, accept, complete. Empty input produced `Hello !` |
| 10:32:34–10:33:14 | Fresh Codex, a4 | Two reads, result recovered and claim released |
| 10:33:23 | OpenCode, a4 | Status and get repeated with absolute server path |

OpenCode resolved an older installation through its own PATH. Setting
`mcp.servers.project-bridge.command[0]` in `opencode.json` to the absolute
a4 executable resolved the mismatch. The same-version retest covered reads
only. A local receipt is evidence, not cryptographic proof of client identity.

The successful Codex sessions reported 20,054 and 20,059 input tokens plus
75,904 and 75,392 cached tokens, and 233 and 280 output tokens respectively.
OpenCode's eight step summaries for the review totaled 15,547 input, 89,344
cache reads, 1,866 output and 129 reasoning tokens as reported by that client.
These include client overhead, exclude unsuccessful attempts, and use
different accounting. They are not an A/B comparison or savings estimate.
See the [controlled recovery exercise](benchmarks.md) for a separate proxy.

Codex MCP operation passed. Start and stop hooks were left unapproved.
OpenCode MCP loading and operation passed after the path correction. Plugin
loading failed and closure was unverified. Neither client is fully certified.
The [terminal GIF](https://raw.githubusercontent.com/iaduartec/project-bridge-oss/main/assets/handoff.gif)
is a separate recording of selected real CLI output with simulated roles.
