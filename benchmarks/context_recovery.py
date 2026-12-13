#!/usr/bin/env python3
"""Context-recovery cost proxy: with vs without Project Bridge (deterministic).

Methodology (honest proxy, NOT a measured agent saving):
  A "no Bridge" agent reconstructs state from files every session:
  AGENTS.md + `git log --oneline -10` + `git status --short`.
  A "with Bridge" agent loads `bridge context` (compact_status_text)
  and only reads files when the status says it needs to.
We measure BYTES (and a bytes/4 token estimate) of both payloads on the
same seeded repo state, plus wall time to produce them. Real token
savings depend on the agent/client and are not claimed here.
Run: python3 benchmarks/context_recovery.py [--json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from project_bridge import bridge, installer  # noqa: E402


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    td = Path(tempfile.mkdtemp(prefix="pb-ctxbench-"))
    _git(td, "init", "-q")
    _git(td, "config", "user.email", "t@example.invalid")
    _git(td, "config", "user.name", "T")
    # Seed a small realistic history (10 commits touching source files).
    for i in range(10):
        (td / "app.py").write_text(f"# module rev {i}\nvalue = {i}\n")
        (td / "notes.md").write_text(f"# notes rev {i}\n")
        _git(td, "add", "-A")
        _git(td, "commit", "-q", "-m", f"feat: iteration {i}")
    # Leave uncommitted work-in-progress (what a switching agent must notice).
    (td / "app.py").write_text("# module rev 10 WIP\nvalue = 10\n")
    (td / "wip.py").write_text("# work in progress\n")

    result = installer.init_project(td, agents=["codex", "opencode"])
    assert result["ok"], result
    # Seed some coordination state through the same APIs agents use.
    bridge.claim_task(td, "wip-feature", scope=["wip.py"], agent="codex", session_id="bench-sess")
    bridge.record_change(td, agent="codex", summary="iterated app module to rev 9",
                         files=["app.py"], tests=["manual"], session_id="bench-sess")
    bridge.record_decision(td, "Keep stdlib-only", agent="codex")
    bridge.request_handoff(td, "opencode", "review", "wip-feature", "Review WIP",
                           "wip.py draft; check API shape.", scope=["wip.py"],
                           from_agent="codex", session_id="bench-sess")

    def scenario_a() -> dict:
        start = time.perf_counter()
        payload = ""
        agents_md = td / "AGENTS.md"
        if agents_md.is_file():
            payload += agents_md.read_text(encoding="utf-8")
        payload += _git(td, "log", "--oneline", "-10")
        payload += _git(td, "status", "--short")
        ms = (time.perf_counter() - start) * 1000
        return {"bytes": len(payload.encode()), "ms": round(ms, 3)}

    def scenario_b() -> dict:
        start = time.perf_counter()
        payload = bridge.compact_status_text(td)
        ms = (time.perf_counter() - start) * 1000
        return {"bytes": len(payload.encode()), "ms": round(ms, 3)}

    a, b = scenario_a(), scenario_b()
    payload = {
        "method": "file-reconstruction proxy (AGENTS.md + git log -10 + git status) vs bridge compact context",
        "seed": "10 commits, 1 WIP change, 1 claim, 1 change, 1 decision, 1 pending handoff",
        "without_bridge": {**a, "est_tokens": round(a["bytes"] / 4)},
        "with_bridge": {**b, "est_tokens": round(b["bytes"] / 4)},
        "bridge_version": bridge.bridge_version(),
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Context recovery proxy — Project Bridge {payload['bridge_version']}")
        print(f"  {payload['method']}")
        print(f"  without: {a['bytes']} B (~{payload['without_bridge']['est_tokens']} tok), {a['ms']} ms")
        print(f"  with:    {b['bytes']} B (~{payload['with_bridge']['est_tokens']} tok), {b['ms']} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
