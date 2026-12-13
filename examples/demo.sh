#!/usr/bin/env bash
# Deterministic terminal demo (record it with asciinema if you like):
#   asciinema rec pb-demo.cast --command "bash examples/demo.sh"
# Creates an isolated temp repo; needs `bridge` on PATH.
set -euo pipefail

DEMO_DIR="$(mktemp -d)"
trap 'rm -rf "$DEMO_DIR"' EXIT
cd "$DEMO_DIR"
git init -q
git config user.email t@example.invalid
git config user.name Demo
echo "# demo project" > README.md
git add -A && git commit -qm "init"

echo '$ bridge init . --agents codex,opencode,claude-code'
bridge init . --agents codex,opencode,claude-code >/dev/null

echo '$ bridge claim demo-task --agent codex --session-id demo-1 --scope README.md'
bridge claim demo-task --agent codex --session-id demo-1 --scope README.md >/dev/null

echo '$ bridge call request_handoff {...codex -> claude-code review...}'
PROJECT_BRIDGE_AGENT=codex bridge call request_handoff '{"to_agent":"claude-code","type":"review","task":"demo-task","title":"Review demo","summary":"Please review the demo change.","scope":["README.md"]}' >/dev/null

echo '$ bridge agents'
bridge agents
echo '$ bridge handoffs --agent claude-code'
bridge handoffs --agent claude-code
echo '$ bridge status   # what any agent loads at session start'
bridge status | head -24
echo "demo repo kept ephemeral; nothing outside the temp dir was touched."
