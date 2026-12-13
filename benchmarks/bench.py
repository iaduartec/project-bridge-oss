#!/usr/bin/env python3
"""Reproducible local benchmarks for Project Bridge (stdlib only).

Measures, in an isolated temp git repo: init time, status latency, compact
context size, record/claim/handoff operation latency, SQLite growth.
No network, no LLM calls. Run: python3 benchmarks/bench.py [--json]

Numbers describe THIS machine/run only; methodology is the script itself.
A/B comparison (with vs without Bridge) requires real agent sessions and is
deliberately not faked here — see docs/audit/oss-readiness.md.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from project_bridge import bridge, installer  # noqa: E402


def _bench(name: str, fn, reps: int) -> dict:
    samples = []
    for _ in range(reps):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return {
        "op": name,
        "reps": reps,
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    td = Path(tempfile.mkdtemp(prefix="pb-bench-"))
    subprocess.check_call(["git", "init", "-q"], cwd=td)
    subprocess.check_call(["git", "config", "user.email", "t@example.invalid"], cwd=td)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=td)
    (td / "README.md").write_text("x\n")
    subprocess.check_call(["git", "add", "README.md"], cwd=td)
    subprocess.check_call(["git", "commit", "-q", "-m", "init"], cwd=td)

    results = []
    start = time.perf_counter()
    init = installer.init_project(td, agents=["codex", "opencode"], kit=False)
    assert init["ok"], init
    results.append({"op": "init (package mode)", "ms": round((time.perf_counter() - start) * 1000, 3)})

    results.append(_bench("project_status", lambda: bridge.project_status(td, "codex"), 50))
    context = bridge.compact_status_text(td)
    results.append({"op": "compact_status_text bytes",
                    "bytes": len(context.encode("utf-8")),
                    "budget_bytes": int(bridge.load_config(td)["status_max_bytes"])})

    n_changes = 100
    results.append(_bench(
        "record_change",
        lambda: bridge.record_change(td, agent="codex", summary="bench change",
                                     files=["README.md"], tests=["bench"],
                                     event_id=None),
        n_changes))

    counter = {"n": 0}

    def claim_release():
        counter["n"] += 1
        task = f"bench-{counter['n']}"
        bridge.claim_task(td, task, agent="opencode", session_id="bench-session")
        bridge.release_task(td, task, agent="opencode", session_id="bench-session")

    results.append(_bench("claim+release", claim_release, 50))

    def handoff_cycle():
        counter["n"] += 1
        created = bridge.request_handoff(
            td, "opencode", "review", f"bench-h-{counter['n']}", "Bench", "review please",
            from_agent="codex")
        hid = created["handoff"]["id"]
        bridge.accept_handoff(td, hid, agent="opencode")
        bridge.complete_handoff(td, hid, "done", "ok", agent="opencode")

    results.append(_bench("handoff create+accept+complete", handoff_cycle, 25))

    db_path = td / ".agents/state/project-bridge.sqlite"
    results.append({
        "op": "sqlite size after bench",
        "bytes": db_path.stat().st_size if db_path.exists() else 0,
        "changes_recorded": n_changes,
    })

    payload = {"bridge_version": bridge.bridge_version(),
               "schema_version": bridge.SCHEMA_VERSION,
               "results": results}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Project Bridge {payload['bridge_version']} (schema {payload['schema_version']})")
        for r in results:
            print(" ", json.dumps(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
