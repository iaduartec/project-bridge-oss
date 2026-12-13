#!/usr/bin/env bash
# Local CLI demo; needs `bridge` on PATH and no agent credentials.
set -euo pipefail

DEMO_DIR="$(mktemp -d)"
trap 'rm -rf "$DEMO_DIR"' EXIT
cd "$DEMO_DIR"
unset PROJECT_BRIDGE_ROOT GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
git init -q
git config user.email demo@example.invalid
git config user.name Demo
printf '# Demo project\n' > README.md
git add README.md
git -c commit.gpgsign=false commit -qm init

bridge init . --agents codex,claude-code >/dev/null
bridge claim demo-task --agent codex --session-id demo-1 --scope README.md >/dev/null
printf '\nA demo change.\n' >> README.md
PROJECT_BRIDGE_AGENT=codex bridge call record_change '{"task":"demo-task","summary":"Updated README","files":["README.md"],"session_id":"demo-1"}' >/dev/null
handoff=$(PROJECT_BRIDGE_AGENT=codex bridge call request_handoff '{"to_agent":"claude-code","type":"review","task":"demo-task","title":"Review demo","summary":"Please review the demo change.","scope":["README.md"],"session_id":"demo-1"}')
handoff_id=$(python3 -c 'import json,sys; result=json.load(sys.stdin); assert result["ok"], result; print(result["handoff"]["id"])' <<< "$handoff")
echo 'codex -> claude-code: review requested'
bridge handoffs --agent claude-code --json | python3 -c 'import json,sys; result=json.load(sys.stdin); assert result["pending_by_agent"]["claude-code"] == 1; print("claude-code sees 1 pending handoff")'
PROJECT_BRIDGE_AGENT=claude-code bridge call accept_handoff "{\"handoff_id\":\"$handoff_id\"}" >/dev/null
PROJECT_BRIDGE_AGENT=claude-code bridge call complete_handoff "{\"handoff_id\":\"$handoff_id\",\"summary\":\"Reviewed README\",\"outcome\":\"approved\"}" >/dev/null
echo 'claude-code completed review: approved'
bridge release demo-task --agent codex --session-id demo-1 --json | python3 -c 'import json,sys; result=json.load(sys.stdin); assert result["ok"] and result["released"] == 1, result'
echo 'codex released claim'
