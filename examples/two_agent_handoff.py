#!/usr/bin/env python3
"""Run a local two-agent handoff without agent credentials.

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
    with tempfile.TemporaryDirectory(prefix="pb-example-") as directory:
        root = Path(directory)
        subprocess.check_call(["git", "init", "-q"], cwd=root)
        subprocess.check_call(["git", "config", "user.email", "demo@example.invalid"], cwd=root)
        subprocess.check_call(["git", "config", "user.name", "Demo"], cwd=root)
        (root / "app.py").write_text("# demo\n")
        subprocess.check_call(["git", "add", "app.py"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init"], cwd=root)

        result = installer.init_project(root, agents=["codex", "claude-code"])
        assert result["ok"], result
        print("initialised temporary project (agents: codex, claude-code)")

        claim = bridge.claim_task(root, "add-greeting", scope=["app.py"],
                                  agent="codex", session_id="codex-demo-1")
        assert claim["ok"], claim
        (root / "app.py").write_text('def greet(name):\n    return f"Hello, {name}!"\n')
        change = bridge.record_change(root, agent="codex", task="add-greeting",
                                      summary="added greet() helper", files=["app.py"],
                                      session_id="codex-demo-1")
        assert change["ok"] and change["recorded"], change
        handoff = bridge.request_handoff(
            root, "claude-code", "review", "add-greeting",
            "Review greet() helper", "Check naming before merge.",
            scope=["app.py"], from_agent="codex", session_id="codex-demo-1")
        assert handoff["ok"], handoff
        hid = handoff["handoff"]["id"]
        print("codex -> claude-code: review requested")

        status = bridge.project_status(root, "claude-code")
        pending = status["handoffs"]["pending_by_agent"]["claude-code"]
        assert pending == 1, status
        print(f"claude-code sees {pending} pending handoff")
        accepted = bridge.accept_handoff(root, hid, agent="claude-code")
        assert accepted["ok"], accepted
        done = bridge.complete_handoff(root, hid, "Reviewed greet()", "approved",
                                       tests=["read the diff"], agent="claude-code")
        assert done["ok"] and done["handoff"]["result"]["outcome"] == "approved", done
        print("claude-code completed review: approved")
        released = bridge.release_task(root, "add-greeting", agent="codex", session_id="codex-demo-1")
        assert released["ok"] and released["released"] == 1, released
        print("codex released claim")
    print("temporary project cleaned up")
    return 0


if __name__ == "__main__":
    sys.exit(main())
