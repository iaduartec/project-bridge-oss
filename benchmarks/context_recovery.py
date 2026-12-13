#!/usr/bin/env python3
"""Scripted recovery in independent plain-file and Bridge fixtures; no model calls."""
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

REPEATS = 20
SCENARIOS = ("short_handoff", "long_log", "competing_claims")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.DEVNULL)


def seed(root: Path, with_bridge: bool, scenario: str) -> None:
    git(root, "init", "-q")
    git(root, "config", "user.email", "bench@example.invalid")
    git(root, "config", "user.name", "Benchmark")
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    git(root, "add", "app.py")
    git(root, "commit", "-qm", "Initial work")
    (root / "app.py").write_text("value = 2  # work in progress\n", encoding="utf-8")
    claims = [("opencode", "wip-feature")]
    if scenario == "competing_claims":
        claims += [("codex", f"other-{i}") for i in range(3)]
    if with_bridge:
        result = installer.init_project(root, agents=["codex", "opencode"])
        assert result["ok"], result
        for agent, task in claims:
            result = bridge.claim_task(root, task, agent=agent, session_id="bench")
            assert result["ok"], result
        if scenario == "competing_claims":
            # Fix ordering without sleeps: the target is older than the other claims.
            conn = bridge.connect(root)
            try:
                conn.execute("UPDATE claims SET created_at=? WHERE task=?", ("2000-01-01T00:00:00Z", "wip-feature"))
                conn.commit()
            finally:
                conn.close()
        if scenario == "long_log":
            for i in range(200):
                result = bridge.record_change(root, agent="codex", summary=f"Historical note {i}: completed unrelated maintenance work.")
                assert result["ok"], result
        result = bridge.record_decision(root, "Keep stdlib-only", agent="codex")
        assert result["ok"], result
        result = bridge.request_handoff(root, "opencode", "review", "wip-feature", "Review WIP",
                                        "Review app.py", scope=["app.py"], from_agent="codex", session_id="bench")
        assert result["ok"], result
    else:
        lines = [f"Active claim: {agent} {task}" for agent, task in claims]
        if scenario == "long_log":
            lines += [f"Historical note {i}: completed unrelated maintenance work." for i in range(200)]
        lines += ["Decision: Keep stdlib-only", "Pending review: wip-feature for opencode; Review app.py"]
        (root / "HANDOFF.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def recover(root: Path, with_bridge: bool) -> dict:
    start = time.perf_counter()
    payload = bridge.compact_status_text(root) if with_bridge else (root / "HANDOFF.md").read_text(encoding="utf-8")
    payloads = [payload]
    calls = int(with_bridge)
    reads = int(not with_bridge)
    if with_bridge:
        claim = "opencode → wip-feature" in payload
        decision = "Recent decisions:\n- Keep stdlib-only" in payload
        # Query full status if the compact output omitted the target claim.
        if not claim:
            status = bridge.project_status(root)
            payloads.append(json.dumps(status, ensure_ascii=False))
            calls += 1
            claim = any(c["agent"] == "opencode" and c["task"] == "wip-feature" for c in status["active_tasks"])
        # Compact status lacks the summary; fetch the recipient's pending handoff.
        handoffs = bridge.get_handoffs(root, status="pending", to_agent="opencode", agent="opencode")
        payloads.append(json.dumps(handoffs, ensure_ascii=False))
        calls += 1
        handoff = any(h["task"] == "wip-feature" and h["to_agent"] == "opencode" and
                      h["summary"] == "Review app.py" for h in handoffs["handoffs"])
    else:
        claim = "Active claim: opencode wip-feature\n" in payload
        decision = "Decision: Keep stdlib-only\n" in payload
        handoff = "Pending review: wip-feature for opencode; Review app.py\n" in payload
    return {"bytes": sum(len(p.encode("utf-8")) for p in payloads),
            "ms": (time.perf_counter() - start) * 1000,
            "consumer_file_reads": reads, "consumer_bridge_calls": calls,
            "claim_found": claim, "decision_found": decision, "handoff_found": handoff,
            "task_success": claim and decision and handoff,
            "would_duplicate_claimed_work": not claim}


def measure(root: Path, with_bridge: bool) -> dict:
    runs = [recover(root, with_bridge) for _ in range(REPEATS)]
    result = runs[-1]
    result["median_ms"] = round(statistics.median(r["ms"] for r in runs), 3)
    del result["ms"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="pb-context-bench-") as temp:
        scenarios = {}
        for name in SCENARIOS:
            a, b = Path(temp) / name / "baseline", Path(temp) / name / "bridge"
            a.mkdir(parents=True)
            b.mkdir()
            seed(a, False, name)
            seed(b, True, name)
            scenarios[name] = {"without_bridge": measure(a, False), "with_bridge": measure(b, True)}
        result = {"bridge_version": bridge.bridge_version(), "repetitions": REPEATS, "scenarios": scenarios}
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"Scripted context recovery — Project Bridge {result['bridge_version']} ({REPEATS} repetitions)")
            for name, values in scenarios.items():
                print(f"{name}: {json.dumps(values)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
