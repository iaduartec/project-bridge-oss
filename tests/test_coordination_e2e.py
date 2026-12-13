#!/usr/bin/env python3
"""Project Bridge end-to-end coordination test.

Drives the REAL MCP stdio server (server.py) over the real JSON-RPC protocol,
once per agent identity, against an ISOLATED temporary git repository so the
shared production database is never touched. This exercises the exact boundary
each client uses (Codex / OpenCode / AGY all spawn the same server command).

Run: python3 .agents/project-bridge/test_coordination_e2e.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from project_bridge import installer as _installer  # noqa: E402
from project_bridge import server as _server  # noqa: E402

SERVER = Path(_server.__file__).resolve()
REPO: Path  # kit-installed staging repo, created in test_client_hook_adapters


def _stage_repo() -> Path:
    global REPO
    REPO = Path(tempfile.mkdtemp(prefix="pb-e2e-stage-"))
    subprocess.check_call(["git", "init", "-q"], cwd=REPO)
    subprocess.check_call(["git", "config", "user.email", "t@example.invalid"], cwd=REPO)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=REPO)
    (REPO / "README.md").write_text("x\n")
    subprocess.check_call(["git", "add", "README.md"], cwd=REPO)
    subprocess.check_call(["git", "commit", "-q", "-m", "init"], cwd=REPO)
    result = _installer.init_project(REPO, agents=["codex", "opencode", "agy"], kit=True)
    assert result["ok"], result
    return REPO

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name} {detail}")


def fresh_repo() -> Path:
    td = Path(tempfile.mkdtemp(prefix="pb-e2e-"))
    subprocess.check_call(["git", "init", "-q"], cwd=td)
    subprocess.check_call(["git", "config", "user.email", "t@e.com"], cwd=td)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=td)
    (td / "README.md").write_text("x\n")
    subprocess.check_call(["git", "add", "README.md"], cwd=td)
    subprocess.check_call(["git", "commit", "-q", "-m", "init"], cwd=td)
    (td / ".agents" / "config").mkdir(parents=True)
    (td / ".agents" / "config" / "bridge.json").write_text(
        json.dumps({"schema_version": 3, "project": {"name": "pb-e2e"}})
    )
    return td


def rpc(agent: str, messages: list[dict], root: Path, timeout: float = 20.0) -> dict:
    """Spawn the real MCP server for `agent` and exchange JSON-RPC messages."""
    env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(root), PROJECT_BRIDGE_AGENT=agent)
    proc = subprocess.Popen(
        [sys.executable, str(SERVER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        cwd=str(root),
    )
    payload = "".join(json.dumps(m) + "\n" for m in messages)
    out, _err = proc.communicate(payload, timeout=timeout)
    responses: dict[int, dict] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "id" in obj:
            responses[obj["id"]] = obj
    return responses


def call(agent: str, tool: str, args: dict | None = None, root: Path | None = None) -> dict:
    root = root or CURRENT_ROOT  # type: ignore[arg-type]
    responses = rpc(
        agent,
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": args or {}}},
        ],
        root,
    )
    result = (responses.get(2) or {}).get("result") or {}
    text = ""
    content = result.get("content") or []
    if content and content[0].get("type") == "text":
        text = content[0]["text"]
    # Errors are returned as isError=true with a JSON body (e.g. conflict=true).
    # Parse the body in both cases and keep the transport flag separately.
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        body = {"_text": text}
    if isinstance(body, dict):
        body["_isError"] = bool(result.get("isError"))
        return body
    return {"_text": text, "_isError": bool(result.get("isError"))}


CURRENT_ROOT: Path | None = None


def test_shared_state_flow() -> None:
    print("E2E 1: Codex → OpenCode → AGY share state over real MCP")
    root = fresh_repo()
    global CURRENT_ROOT
    CURRENT_ROOT = root
    try:
        created = call("codex", "request_handoff", {
            "to_agent": "opencode", "type": "review", "task": "review-auth",
            "title": "Review auth", "summary": "Check correctness and regressions.",
            "scope": ["lib/auth.ts"], "priority": "normal",
        })
        check("codex publishes handoff", created.get("ok") is True, str(created))
        hid = created.get("handoff", {}).get("id")
        check("handoff id allocated", bool(hid and str(hid).startswith("H-")), str(hid))

        inbox = call("opencode", "get_handoffs", {})
        check("opencode sees pending handoff", inbox.get("count") == 1 and inbox["handoffs"][0]["status"] == "pending", str(inbox))

        accepted = call("opencode", "accept_handoff", {"handoff_id": hid})
        check("opencode accepts handoff", accepted.get("ok") is True and accepted["handoff"]["status"] == "accepted", str(accepted))

        change = call("opencode", "record_change", {"summary": "opencode edited auth", "files": ["lib/auth.ts"], "task": "review-auth"})
        check("opencode records change", change.get("ok") is True and bool(change.get("event_id")), str(change))

        seen = call("agy", "recent_changes", {"limit": 5})
        check("agy sees opencode change", any(c["agent"] == "opencode" for c in seen.get("changes", [])), str(seen))

        done = call("opencode", "complete_handoff", {
            "handoff_id": hid, "summary": "Reviewed.", "outcome": "changes_requested",
            "findings": [{"severity": "high", "file": "lib/auth.ts", "line": 10, "summary": "missing check"}],
            "tests": ["pnpm test"], "recommended_action": "Fix expiration check.",
        })
        check("opencode completes handoff", done.get("ok") is True and done["handoff"]["status"] == "completed", str(done))

        back = call("codex", "get_handoffs", {"from_agent": "codex", "status": "completed"})
        results = back.get("handoffs", [])
        check("codex receives completed result", results and results[0].get("result", {}).get("outcome") == "changes_requested", str(back))
    finally:
        shutil.rmtree(root, ignore_errors=True)
        CURRENT_ROOT = None


def test_claim_conflict_and_ownership() -> None:
    print("E2E 2: advisory claims show conflicts; handoff accept is exclusive")
    root = fresh_repo()
    global CURRENT_ROOT
    CURRENT_ROOT = root
    try:
        a = call("agy", "claim_task", {"task": "review-contact", "scope": ["components/ContactForm.tsx"], "session_id": "agy-1"})
        check("agy claims first", a.get("ok") is True and a.get("conflict") is False, str(a))
        b = call("codex", "claim_task", {"task": "fix-contact", "scope": ["components/ContactForm.tsx"], "session_id": "codex-1"})
        check("codex is denied overlapping claim", b.get("ok") is False and b.get("conflict") is True, str(b))

        created = call("codex", "request_handoff", {
            "to_agent": "opencode", "type": "test", "task": "concurrent",
            "title": "Concurrent", "summary": "Concurrent accept test.",
        })
        hid = created["handoff"]["id"]

        def accept():
            return call("opencode", "accept_handoff", {"handoff_id": hid})

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: accept(), range(2)))
        ok = sum(1 for r in results if r.get("ok") is True)
        conflict = sum(1 for r in results if r.get("conflict") is True)
        check("exactly one accept succeeds", ok == 1 and conflict == 1, str(results))
    finally:
        shutil.rmtree(root, ignore_errors=True)
        CURRENT_ROOT = None


def test_idempotency_and_persistence() -> None:
    print("E2E 3: duplicate auto-events are idempotent; state survives new processes")
    root = fresh_repo()
    global CURRENT_ROOT
    CURRENT_ROOT = root
    try:
        a1 = call("opencode", "record_change", {"auto": True})
        a2 = call("opencode", "record_change", {"auto": True})
        check("first auto-record stored", a1.get("ok") is True and not a1.get("skipped"), str(a1))
        check("duplicate auto-record reported as duplicate", a2.get("ok") is True and a2.get("duplicate") is True, str(a2))

        # New process (fresh server) must still see the persisted change.
        seen = call("codex", "recent_changes", {"limit": 5})
        check("state persists across processes", seen.get("count", 0) >= 1, str(seen))
    finally:
        shutil.rmtree(root, ignore_errors=True)
        CURRENT_ROOT = None


def test_negative_broken_adapter() -> None:
    print("E2E 4: a broken MCP command is detected as a failure (negative control)")
    broken = "exec /nonexistent/project-bridge-missing mcp"
    proc = subprocess.run(
        ["sh", "-c", broken],
        input='{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n',
        capture_output=True, text=True, timeout=15,
    )
    has_tools = '"tools"' in proc.stdout
    check("broken adapter yields no tools", not has_tools, proc.stdout[:120])
    check("broken adapter exits non-zero", proc.returncode != 0, str(proc.returncode))


def _run_hook(command: str, stdin: str = "{}") -> subprocess.CompletedProcess:
    # PROJECT_BRIDGE_PROBE: this harness runs against the real repository, so its
    # invocations must not be recorded as client operations by the doctor.
    return subprocess.run(
        ["sh", "-c", command], input=stdin, capture_output=True, text=True, timeout=20,
        cwd=str(REPO), env=dict(os.environ, PROJECT_BRIDGE_PROBE="1"),
    )


def test_client_hook_adapters() -> None:
    print("E2E 5: real hook adapters wired in client configs")
    if sys.platform == "win32":
        print("  SKIP  hook adapters require POSIX sh (kit templates); skipped on Windows")
        return
    _stage_repo()
    # AGY CLI workspace hooks (.agents/hooks.json: loaded by the CLI, verified in its log).
    agy_hooks = json.loads((REPO / ".agents/hooks.json").read_text())
    pre = agy_hooks["project-bridge-status"]["PreInvocation"][0]["command"]
    stop = agy_hooks["project-bridge-autorecord"]["Stop"][0]["command"]
    r = _run_hook(pre)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        out = {}
    steps = out.get("injectSteps") or []
    msg = steps[0].get("ephemeralMessage", "") if steps else ""
    check("AGY PreInvocation emits injectSteps", bool(steps), r.stdout[:160])
    check("AGY status injected into context", "PROJECT" in msg and "HANDOFFS" in msg, msg[:120])
    r = _run_hook(stop)
    check("AGY Stop emits empty object", r.stdout.strip() == "{}", r.stdout[:80])

    # Codex SessionStart hook.
    codex_hooks = json.loads((REPO / ".codex/hooks.json").read_text())
    start = codex_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    r = _run_hook(start)
    check("Codex SessionStart emits status text", "PROJECT" in r.stdout and "HANDOFFS" in r.stdout, r.stdout[:120])


def main() -> int:
    test_shared_state_flow()
    test_claim_conflict_and_ownership()
    test_idempotency_and_persistence()
    test_negative_broken_adapter()
    test_client_hook_adapters()
    print(f"\nE2E TOTAL: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
