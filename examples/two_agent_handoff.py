#!/usr/bin/env python3
"""Runnable example: Codex hands work to Claude Code, no shared chat needed.

Creates an isolated temp git repo, initialises Project Bridge, then runs a
full handoff lifecycle through the same Python API the MCP tools expose.
Run: python3 examples/two_agent_handoff.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from project_bridge import bridge, installer  # noqa: E402


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="pb-example-"))
    subprocess.check_call(["git", "init", "-q"], cwd=root)
    subprocess.check_call(["git", "config", "user.email", "t@example.invalid"], cwd=root)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=root)
    (root / "app.py").write_text("# demo\n")
    subprocess.check_call(["git", "add", "app.py"], cwd=root)
    subprocess.check_call(["git", "commit", "-q", "-m", "init"], cwd=root)

    result = installer.init_project(root, agents=["codex", "claude-code"])
    assert result["ok"], result
    print(f"initialised {root.name} (agents: codex, claude-code)")

    # Codex claims the scope, does the work, records it, hands review to Claude.
    claim = bridge.claim_task(root, "add-greeting", scope=["app.py"],
                              agent="codex", session_id="codex-demo-1")
    assert claim["ok"], claim
    bridge.record_change(root, agent="codex", task="add-greeting",
                         summary="added greet() helper", files=["app.py"],
                         tests=["manual run"], session_id="codex-demo-1")
    handoff = bridge.request_handoff(
        root, "claude-code", "review", "add-greeting",
        "Review greet() helper", "Check edge cases and naming before merge.",
        scope=["app.py"], from_agent="codex", session_id="codex-demo-1")
    assert handoff["ok"], handoff
    hid = handoff["handoff"]["id"]
    print(f"codex -> claude-code handoff {hid} created")

    # Claude Code picks it up cold: status shows the pending handoff.
    status = bridge.project_status(root, "claude-code")
    print(f"claude-code sees {status['handoffs']['pending_by_agent']['claude-code']} pending handoff(s)")
    bridge.accept_handoff(root, hid, agent="claude-code")
    done = bridge.complete_handoff(
        root, hid, "Reviewed greet()", "approved",
        findings=[{"severity": "low", "file": "app.py", "line": 2,
                   "summary": "consider handling empty name"}],
        tests=["read the diff"], recommended_action="merge as-is", agent="claude-code")
    assert done["ok"], done
    print(f"claude-code completed {hid}: outcome={done['handoff']['result']['outcome']}")
    print("context Claude Code would inject at session start:")
    print(bridge.compact_status_text(root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
