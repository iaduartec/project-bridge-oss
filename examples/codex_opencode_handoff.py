#!/usr/bin/env python3
"""Runnable example: Codex <-> OpenCode handoffs in both directions.

Deterministic (no live models): drives the same engine APIs the MCP tools
expose, in an isolated temp git repo. This is the exact shape of payload
each real client sends when it calls request_handoff / accept_handoff /
complete_handoff. Run: python3 examples/codex_opencode_handoff.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from project_bridge import bridge, installer  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="pb-example-cx-oc-") as directory:
        return run_demo(Path(directory))


def run_demo(root: Path) -> int:
    subprocess.check_call(["git", "init", "-q"], cwd=root)
    subprocess.check_call(["git", "config", "user.email", "t@example.invalid"], cwd=root)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=root)
    (root / "auth.py").write_text("# auth module\n")
    subprocess.check_call(["git", "add", "auth.py"], cwd=root)
    subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init"], cwd=root)

    result = installer.init_project(root, agents=["codex", "opencode"])
    assert result["ok"], result

    # 1) Codex implements, hands a review to OpenCode.
    bridge.claim_task(root, "token-refresh", scope=["auth.py"],
                      agent="codex", session_id="codex-sess-1")
    bridge.record_change(root, agent="codex", task="token-refresh",
                         summary="rotating refresh tokens", files=["auth.py"],
                         tests=["pytest tests/test_auth.py (42 passed)"],
                         session_id="codex-sess-1")
    h1 = bridge.request_handoff(
        root, "opencode", "review", "token-refresh", "Review token rotation",
        "Check replay window and error handling. Tests: pytest tests/test_auth.py.",
        scope=["auth.py"], priority="high", from_agent="codex", session_id="codex-sess-1")
    assert h1["ok"], h1
    print(f"codex -> opencode: {h1['handoff']['id']} (review)")

    # 2) OpenCode accepts cold, completes with findings, hands a fix back.
    bridge.accept_handoff(root, h1["handoff"]["id"], agent="opencode")
    done = bridge.complete_handoff(
        root, h1["handoff"]["id"], "Reviewed rotation logic", "changes_requested",
        findings=[{"severity": "high", "file": "auth.py", "line": 42,
                   "summary": "replay window not checked on reuse"}],
        tests=["read diff", "ran auth tests locally"],
        recommended_action="check reuse before issuing new token", agent="opencode")
    assert done["ok"], done
    h2 = bridge.request_handoff(
        root, "codex", "implement", "token-refresh-fix", "Fix replay check",
        "Add reuse detection per review finding (auth.py:42).",
        scope=["auth.py"], from_agent="opencode", session_id="opencode-sess-1")
    assert h2["ok"], h2
    print(f"opencode -> codex: {h2['handoff']['id']} (implement fix)")

    # 3) Either side resumes later from shared context alone (no chat replay).
    status = bridge.project_status(root, "codex")
    print(f"codex resumes: pending_for_codex={status['handoffs']['pending_by_agent']['codex']}, "
          f"unread_results={status['handoffs']['completed_unread']}")
    print("compact context either agent would inject at session start:")
    print(bridge.compact_status_text(root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
