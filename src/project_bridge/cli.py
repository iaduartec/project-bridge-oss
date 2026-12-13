"""Project Bridge CLI (`bridge` console script).

Subcommands: init, integrate, uninstall, status, context, doctor, tasks,
claim, release, agents, handoffs, handoff, export, mcp, call, version.
Legacy kit subcommands (status/auto-record/agy-stop/...) delegate to
bridge._cli() so existing hooks keep working unchanged.

Exit codes: 0 ok, 1 domain failure (payload ok=false), 2 usage error.
All data commands accept --json for automation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import bridge, installer

LEGACY_COMMANDS = {
    # NOTE: "call" is intentionally NOT here — the console CLI implements it
    # (TOOL + optional JSON argument/stdin). The legacy stdin-only form
    # remains available as `python3 -m project_bridge.bridge call TOOL`.
    "auto-record", "json-status", "agy-project-name",
    "agy-ensure-binding", "agy-stop", "agy-preinvocation",
}


def _root_for(target: str | None) -> Path:
    return bridge.repo_root(Path(target) if target else None)


def _write_private(path: Path, text: str) -> None:
    """Write a text file owner-only on POSIX from creation (exports and
    backups can contain coordination summaries)."""
    import os
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)
    if os.name == "posix":
        try:
            path.chmod(0o600)
        except OSError:
            pass


def _emit(payload, as_json: bool, text: str | None = None) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    elif text is not None:
        print(text)
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if not (isinstance(payload, dict) and payload.get("ok") is False) else 1


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bridge",
        description="Project Bridge — shared context and coordination for multiple AI coding agents. "
                    "Git remains authoritative for code.",
    )
    sub = p.add_subparsers(dest="cmd")

    def add(name, **kw):
        return sub.add_parser(name, **kw)

    sp = add("init", help="Initialise Project Bridge in a git repo (default: cwd)")
    sp.add_argument("path", nargs="?", default=".")
    sp.add_argument("--agents", default="codex,opencode",
                    help="Comma-separated integrations: codex,opencode,agy,claude-code,gemini-cli")
    sp.add_argument("--kit", action="store_true",
                    help="Also copy the engine into .agents/ (offline kit mode)")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")

    sp = add("integrate", help="Add one agent integration to an initialised repo")
    sp.add_argument("agent")
    sp.add_argument("path", nargs="?", default=".")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")

    sp = add("uninstall", help="Remove Project Bridge config/integrations (state kept unless --purge-state)")
    sp.add_argument("path", nargs="?", default=".")
    sp.add_argument("--agent", default=None, help="Only remove this agent's integration")
    sp.add_argument("--purge-state", action="store_true", help="Delete .agents/state/ (SQLite ledger)")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")

    sp = add("status", help="Compact project status")
    sp.add_argument("path", nargs="?", default=None)
    sp.add_argument("--agent", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("context", help="Compact shared-context text for agent injection (status text)")
    sp.add_argument("path", nargs="?", default=None)
    sp.add_argument("--agent", default=None)

    sp = add("doctor", help="Evidence-based diagnostics (config, storage, integrations, operation receipts)")
    sp.add_argument("path", nargs="?", default=None)
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--offline", action="store_true", help="Skip client and configured MCP commands. Use live checks only in trusted projects.")
    sp.add_argument("--strict", action="store_true", help="Exit 2 when operation evidence is pending")

    sp = add("tasks", help="List task claims and outcomes")
    sp.add_argument("path", nargs="?", default=None)
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--json", action="store_true")

    sp = add("claim", help="Claim a task/scope (advisory lock with TTL)")
    sp.add_argument("task")
    sp.add_argument("--scope", default=None, help="Comma-separated repo-relative paths")
    sp.add_argument("--ttl", type=int, default=None)
    sp.add_argument("--agent", default=None)
    sp.add_argument("--session-id", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("release", help="Release a claimed task")
    sp.add_argument("task")
    sp.add_argument("--agent", default=None)
    sp.add_argument("--session-id", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("agents", help="Known/observed agents with evidence-based state")
    sp.add_argument("path", nargs="?", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("handoffs", help="Handoff summary for an agent (default: detected agent)")
    sp.add_argument("--agent", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("handoff", help="Show one handoff by ID")
    sp.add_argument("handoff_id")
    sp.add_argument("--agent", default=None)
    sp.add_argument("--json", action="store_true")

    sp = add("export", help="Export a recent JSON snapshot (up to 50 per category, not a backup)")
    sp.add_argument("--out", default=None, help="Write to file instead of stdout")

    sp = add("backup", help="Create a restorable snapshot of this project's coordination state")
    sp.add_argument("--out", default=None, help="Backup file path (default: <repo>-backup-<timestamp>.zip)")
    sp.add_argument("--json", action="store_true")

    sp = add("restore", help="Restore a backup created by `bridge backup` (stop Bridge clients first)")
    sp.add_argument("path", help="Backup .zip created by `bridge backup`")
    sp.add_argument("--force", action="store_true", help="Overwrite a non-empty state directory")
    sp.add_argument("--json", action="store_true")

    add("mcp", help="Run the MCP stdio server (used by agent MCP configs)")

    sp = add("call", help="Call an MCP tool with inline JSON or stdin")
    sp.add_argument("tool")
    sp.add_argument("arguments", nargs="?", default=None,
                    help="JSON object (default: read stdin)")

    add("version", help="Print Project Bridge version")
    return p


def _main_mcp(args) -> int:
    from . import server
    server.ROOT = bridge.repo_root()
    server.main()
    return 0


def _main_doctor(args) -> int:
    from . import doctor
    argv = ["bridge-doctor"]
    if args.json:
        argv.append("--json")
    if args.offline:
        argv.append("--offline")
    if args.strict:
        argv.append("--strict")
    old_argv, old_root = sys.argv, None
    if args.path:
        # doctor.check resolves via bridge.repo_root(); honour explicit path.
        import os
        old_root = os.environ.get("PROJECT_BRIDGE_ROOT")
        os.environ["PROJECT_BRIDGE_ROOT"] = str(Path(args.path).resolve())
    sys.argv = argv
    try:
        return doctor.main()
    finally:
        sys.argv = old_argv
        if args.path:
            import os
            if old_root is None:
                os.environ.pop("PROJECT_BRIDGE_ROOT", None)
            else:
                os.environ["PROJECT_BRIDGE_ROOT"] = old_root


def main(argv: list[str] | None = None) -> int:
    # Status/JSON output is UTF-8 by contract; on cp1252 consoles (Windows)
    # printing arrows/accented text would otherwise raise UnicodeEncodeError.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - stream may be replaced by embedders
        pass
    raw = list(sys.argv[1:] if argv is None else argv)
    # Legacy single-word delegation (hooks/scripts compatibility).
    if raw and raw[0] in LEGACY_COMMANDS:
        return bridge._cli(["bridge", *raw])
    if raw and raw[0] == "adapter":
        # Internal lifecycle dispatch used by the Codex hooks launcher
        # fallback (PATH `bridge` when no local pin exists). Same contract
        # as `python3 -m project_bridge.adapter`: receipts, no payloads out.
        from . import adapter
        old_argv = sys.argv
        sys.argv = ["bridge-adapter", *raw[1:]]
        try:
            adapter.main()
        except Exception as exc:  # noqa: BLE001 - mirror adapter's __main__ guard
            print(f"project-bridge adapter failed ({type(exc).__name__}); run bridge doctor", file=sys.stderr)
            return 1
        finally:
            sys.argv = old_argv
        return 0
    if raw and raw[0] == "status" and "--json" not in raw and "-h" not in raw and "--help" not in raw:
        # Text status remains the historical default; --json handled below.
        pass  # fall through to argparse for path/agent support

    parser = _build_parser()
    args = parser.parse_args(raw)
    cmd = args.cmd

    if cmd is None:
        parser.print_help()
        return 2
    if cmd == "version":
        root = _root_for(None)
        print(f"Project Bridge {bridge.bridge_version()} (schema {bridge.db_schema_version(root)})")
        return 0
    if cmd == "init":
        agents = [a.strip() for a in args.agents.split(",") if a.strip()]
        result = installer.init_project(Path(args.path), agents=agents, kit=args.kit,
                                        dry_run=args.dry_run)
        if args.json or result.get("ok") is False:
            return _emit(result, True)
        lines = [f"Project Bridge {bridge.bridge_version()} → {result['root']}",
                 f"mode: {result['mode']}  integrations: {', '.join(result['integrations'])}"]
        if result.get("backup"):
            lines.append(f"backup: {result['backup']}")
        for f in result["files"]:
            mark = {"added": "+", "updated": "~", "already-installed": "=", "conflict": "!"}.get(f["action"], "?")
            lines.append(f"  {mark} {f['path']}  ({f['action']})")
        if any(f["action"] == "conflict" for f in result["files"]):
            lines.append("conflicts left untouched — resolve manually (see docs)")
        print("\n".join(lines))
        return 0
    if cmd == "integrate":
        result = installer.integrate_agent(Path(args.path), args.agent, dry_run=args.dry_run)
        return _emit(result, args.json or result.get("ok") is False)
    if cmd == "uninstall":
        result = installer.uninstall_project(Path(args.path), agent=args.agent,
                                             purge_state=args.purge_state, dry_run=args.dry_run)
        return _emit(result, args.json or result.get("ok") is False)
    if cmd == "status":
        root = _root_for(args.path)
        if args.json:
            return _emit(bridge.project_status(root, args.agent), True)
        print(bridge.compact_status_text(root) if not args.agent else
              json.dumps(bridge.project_status(root, args.agent), indent=2))
        return 0
    if cmd == "context":
        root = _root_for(args.path)
        if args.agent:
            import os
            os.environ["PROJECT_BRIDGE_AGENT"] = args.agent
        print(bridge.compact_status_text(root))
        return 0
    if cmd == "doctor":
        return _main_doctor(args)
    if cmd == "mcp":
        return _main_mcp(args)
    if cmd == "tasks":
        root = _root_for(args.path)
        result = bridge.get_tasks(root, limit=args.limit)
        if args.json:
            return _emit(result, True)
        for t in result.get("tasks", []):
            print(f"- {t['agent']}: {t['task']} [{t['status']}] scope={','.join(t['scope'])}")
        return 0
    if cmd == "claim":
        root = _root_for(None)
        scope = [s.strip() for s in args.scope.split(",") if s.strip()] if args.scope else None
        result = bridge.claim_task(root, args.task, scope=scope, agent=args.agent,
                                   ttl_seconds=args.ttl, session_id=args.session_id)
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "release":
        root = _root_for(None)
        result = bridge.release_task(root, args.task, agent=args.agent, session_id=args.session_id)
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "agents":
        root = _root_for(args.path)
        result = bridge.agent_registry(root)
        if args.json:
            return _emit(result, True)
        for a in result["agents"]:
            print(f"- {a['agent']:<14} {a['state']:<9} claims={a['active_claims']} "
                  f"pending_handoffs={a['pending_handoffs']} blocked={a['blocked_tasks']}")
        return 0
    if cmd == "handoffs":
        root = _root_for(None)
        result = bridge.handoff_summary(root, args.agent)
        if args.json:
            print(json.dumps(result, indent=2))
            return 0
        print("HANDOFFS")
        for name, count in sorted(result["pending_by_agent"].items()):
            print(f"Pending for {name.capitalize():<12} {count}")
        print(f"In progress             {result['in_progress']}")
        print(f"Completed unread        {result['completed_unread']}")
        return 0
    if cmd == "handoff":
        root = _root_for(None)
        result = bridge.get_handoffs(root, handoff_id=args.handoff_id, agent=args.agent)
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok") else 1
    if cmd == "backup":
        import time
        root = _root_for(None)
        out = Path(args.out) if args.out else Path.cwd() / f"{root.name}-backup-{time.strftime('%Y%m%d-%H%M%S')}.zip"
        try:
            result = bridge.create_backup(root, out)
        except (ValueError, OSError) as exc:
            return _emit({"ok": False, "error": str(exc)}, True)
        if args.json:
            return _emit(result, True)
        print(f"backup: {result['backup']} ({result['bytes']} bytes, project {result['project_id']})")
        return 0
    if cmd == "restore":
        root = _root_for(None)
        try:
            result = bridge.restore_backup(root, Path(args.path), force=args.force)
        except (ValueError, OSError) as exc:
            return _emit({"ok": False, "error": str(exc)}, True)
        if args.json:
            return _emit(result, True)
        print(f"restored state from {result['restored_from']} (project {result['project_id']})")
        return 0
    if cmd == "export":
        data = bridge.export_project(_root_for(None))
        text = json.dumps(data, indent=2, ensure_ascii=False)
        if args.out:
            _write_private(Path(args.out), text + "\n")
            print(f"exported to {args.out}")
        else:
            print(text)
        return 0
    if cmd == "call":
        raw_args = args.arguments
        if raw_args is None:
            raw_args = sys.stdin.read()
        try:
            payload = json.loads(raw_args) if raw_args.strip() else {}
        except ValueError:
            print(json.dumps({"ok": False, "error": "arguments must be a JSON object"}))
            return 2
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "arguments must be a JSON object"}))
            return 2
        return _call_tool(root=_root_for(None), tool=args.tool, arguments=payload)
    parser.print_help()
    return 2


def _call_tool(root, tool: str, arguments: dict) -> int:
    from . import server
    server.ROOT = root
    result = server.call_tool(tool, arguments)
    text = result["content"][0]["text"]
    try:
        print(json.dumps(json.loads(text), ensure_ascii=False))
    except ValueError:
        print(json.dumps({"ok": False, "error": text}, ensure_ascii=False))
    return 1 if result["isError"] else 0


if __name__ == "__main__":
    sys.exit(main())
