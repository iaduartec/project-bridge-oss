#!/usr/bin/env python3
"""project-bridge — minimal MCP stdio server (JSON-RPC 2.0).

Deterministic coordination tools only. No LLM calls. Offline.
Protocol: MCP initialize / tools/list / tools/call / ping / notifications.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Ensure sibling import works when launched with absolute path (kit-copy mode)
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from . import bridge  # package mode (pip/uv/pipx install)
except ImportError:  # kit-copy mode: flat files under .agents/project-bridge/
    import bridge  # noqa: E402

# Legacy (initialize-handshake) revisions this server implements. Per MCP
# lifecycle rules the server replies with the client's requested version when
# supported, otherwise a version it supports. Modern (2026-07-28) clients use
# server/discover instead of initialize; dual-era clients fall back to legacy.
LEGACY_PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
PROTOCOL_VERSION = "2025-11-25"
MODERN_PROTOCOL_VERSION = "2026-07-28"
SUPPORTED_VERSIONS = [MODERN_PROTOCOL_VERSION, *reversed(LEGACY_PROTOCOL_VERSIONS)]
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
SERVER_INFO = {"name": "project-bridge", "version": bridge.bridge_version()}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "project_status",
        "description": (
            "Compact multi-agent project status: branch, HEAD, working tree, "
            "active claims, recent changes, decisions. Prefer this at session start. "
            "Git remains authoritative for code."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent": {
                    "type": "string",
                    "pattern": "^[a-z][a-z0-9_-]{0,29}$",
                    "description": "Override agent identity slug, e.g. codex/opencode/agy/claude-code/gemini-cli or a custom slug (optional; auto-detected)",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "recent_changes",
        "description": "List recent recorded coordination changes (default limit 5).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                "since": {"type": "string", "description": "ISO timestamp lower bound"},
                "path": {"type": "string", "description": "Repo-relative path filter"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "record_change",
        "description": (
            "Record what you changed: summary, files, tests run, decisions, issues, "
            "next_action. Do not include secrets or full file contents. "
            "Call after meaningful work."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent": {"type": "string"},
                "task": {"type": "string"},
                "summary": {"type": "string"},
                "files": {"type": "array", "items": {"type": "string"}},
                "tests": {"type": "array", "items": {"type": "string"}},
                "decisions": {"type": "array", "items": {"type": "string"}},
                "issues": {"type": "array", "items": {"type": "string"}},
                "next_action": {"type": "string"},
                "auto": {
                    "type": "boolean",
                    "description": "If true, fill empty fields from git status only",
                },
                "event_id": {"type": "string", "description": "Stable retry key for this event"},
                "session_id": {"type": "string", "description": "Stable caller session ID. Required for task ownership when client environment lacks a session; persist it across resume."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "claim_task",
        "description": (
            "Advisory claim on a task/scope so other agents see a conflict warning. "
            "Does not hard-block work. TTL prevents stale locks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string"},
                "scope": {"type": "array", "items": {"type": "string"}},
                "agent": {"type": "string"},
                "ttl_seconds": {"type": "integer", "minimum": 60, "maximum": 86400},
                "session_id": {"type": "string", "description": "Stable caller session ID. Required for task ownership when client environment lacks a session; persist it across resume."},
            },
            "required": ["task"],
            "additionalProperties": False,
        },
    },
    {
        "name": "release_task",
        "description": "Release a previously claimed task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string"},
                "agent": {"type": "string"},
                "session_id": {"type": "string", "description": "Stable caller session ID. Required for task ownership when client environment lacks a session; persist it across resume."},
            },
            "required": ["task"],
            "additionalProperties": False,
        },
    },
    {
        "name": "active_tasks",
        "description": "List non-expired task claims from all agents.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_tasks",
        "description": "Get recent task states, including abandoned claims and stale verification.",
        "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "additionalProperties": False},
    },
    {
        "name": "update_task",
        "description": "Owner records active, blocked, declared_completed or verified state; verified needs test evidence.",
        "inputSchema": {"type": "object", "properties": {
            "task": {"type": "string"}, "status": {"type": "string", "enum": ["active", "blocked", "declared_completed", "verified"]},
            "agent": {"type": "string"}, "session_id": {"type": "string", "description": "Stable caller session ID. Required for task ownership when client environment lacks a session; persist it across resume."}, "summary": {"type": "string"},
            "tests": {"type": "array", "items": {"type": "string"}}, "issues": {"type": "array", "items": {"type": "string"}},
            "next_action": {"type": "string"}}, "required": ["task", "status"], "additionalProperties": False},
    },
    {
        "name": "get_decisions",
        "description": "List recent recorded technical decisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "record_decision",
        "description": "Record a short durable technical decision (title + optional detail).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "detail": {"type": "string"},
                "agent": {"type": "string"},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
    },
    {
        "name": "request_handoff",
        "description": "Leave a bounded structured task for another known agent. Does not start or spawn an agent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to_agent": {"type": "string", "pattern": "^[a-z][a-z0-9_-]{0,29}$"},
                "type": {"type": "string", "enum": ["review", "implement", "investigate", "test", "second_opinion"]},
                "task": {"type": "string", "maxLength": 200},
                "title": {"type": "string", "maxLength": 200},
                "summary": {"type": "string", "maxLength": 4096},
                "scope": {"type": "array", "items": {"type": "string"}, "maxItems": 50},
                "priority": {"type": "string", "enum": ["low", "normal", "high"]},
                "base_commit": {"type": "string"},
                "event_id": {"type": "string"},
                "session_id": {"type": "string", "description": "Stable caller session ID. Required for task ownership when client environment lacks a session; persist it across resume."},
            },
            "required": ["to_agent", "type", "task", "title", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_handoffs",
        "description": "List the current agent's incoming handoffs by default, or filter by status, recipient, sender, id and limit. To recover a sent review, pass handoff_id alone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["pending", "accepted", "in_progress", "completed", "declined", "cancelled"]},
                "to_agent": {"type": "string", "pattern": "^[a-z][a-z0-9_-]{0,29}$"},
                "from_agent": {"type": "string", "pattern": "^[a-z][a-z0-9_-]{0,29}$"},
                "handoff_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "accept_handoff",
        "description": "Atomically accept a pending handoff assigned to the current agent.",
        "inputSchema": {
            "type": "object",
            "properties": {"handoff_id": {"type": "string"}},
            "required": ["handoff_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "complete_handoff",
        "description": "Complete an accepted handoff with a concise structured result. Record code changes separately with record_change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "handoff_id": {"type": "string"},
                "summary": {"type": "string", "maxLength": 4096},
                "outcome": {"type": "string", "maxLength": 200},
                "findings": {"type": "array", "maxItems": 50, "items": {"type": "object"}},
                "tests": {"type": "array", "maxItems": 50, "items": {"type": "string"}},
                "recommended_action": {"type": "string", "maxLength": 2048},
            },
            "required": ["handoff_id", "summary", "outcome"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agent_registry",
        "description": "List known and observed agents with evidence-based state (available/seen/active/busy/blocked/unknown), last change, claims and handoff counts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "cancel_handoff",
        "description": "Cancel a pending, accepted or in-progress handoff as one of its two participants.",
        "inputSchema": {
            "type": "object",
            "properties": {"handoff_id": {"type": "string"}, "reason": {"type": "string", "maxLength": 500}},
            "required": ["handoff_id"],
            "additionalProperties": False,
        },
    },
]


def _root() -> Path:
    # Prefer env from hook; else discover from cwd / script location
    env_root = os.environ.get("PROJECT_BRIDGE_ROOT")
    if env_root and Path(env_root).is_dir():
        return Path(env_root).resolve()
    # Kit-copy mode: script lives at <root>/.agents/project-bridge/server.py
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / ".agents" / "project-bridge" / "server.py").is_file():
        return candidate
    # Package mode: discover from cwd (git toplevel / PROJECT_BRIDGE_ROOT).
    return bridge.repo_root()


ROOT = _root()
# Persistent processes certify only the implementation loaded at startup.
# Re-reading disk on every call would credit updates without loading them.
LOADED_AGENT = bridge.detect_agent()
LOADED_CONFIG_HASH = bridge.adapter_config_hash(ROOT, LOADED_AGENT)
LOADED_BRIDGE_VERSION = SERVER_INFO["version"]


def _text_result(payload: Any) -> dict[str, Any]:
    if isinstance(payload, str):
        text = payload
    else:
        try:
            text = json.dumps(payload, ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            text = str(payload)
    # Keep normal status compact, while allowing one structured result to be
    # inspected without silently dropping its findings.
    if len(text) > 16000:
        text = text[:15990] + "\n…truncated"
    return {"content": [{"type": "text", "text": text}], "isError": isinstance(payload, dict) and payload.get("ok") is False}


def _err_result(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "project_status":
            return _text_result(bridge.project_status(ROOT, args.get("agent")))
        if name == "recent_changes":
            return _text_result(
                bridge.recent_changes(
                    ROOT,
                    limit=args.get("limit"),
                    since=args.get("since"),
                    path=args.get("path"),
                )
            )
        if name == "record_change":
            return _text_result(
                bridge.record_change(
                    ROOT,
                    agent=args.get("agent"),
                    task=args.get("task") or "",
                    summary=args.get("summary") or "",
                    files=args.get("files"),
                    tests=args.get("tests"),
                    decisions=args.get("decisions"),
                    issues=args.get("issues"),
                    next_action=args.get("next_action") or "",
                    auto=bool(args.get("auto")),
                    event_id=args.get("event_id"),
                    session_id=args.get("session_id"),
                )
            )
        if name == "claim_task":
            return _text_result(
                bridge.claim_task(
                    ROOT,
                    task=args.get("task") or "",
                    scope=args.get("scope"),
                    agent=args.get("agent"),
                    ttl_seconds=args.get("ttl_seconds"),
                    session_id=args.get("session_id"),
                )
            )
        if name == "release_task":
            return _text_result(
                bridge.release_task(
                    ROOT, task=args.get("task") or "", agent=args.get("agent"), session_id=args.get("session_id")
                )
            )
        if name == "active_tasks":
            return _text_result(bridge.active_tasks(ROOT))
        if name == "get_tasks":
            return _text_result(bridge.get_tasks(ROOT, limit=args.get("limit") or 20))
        if name == "update_task":
            return _text_result(bridge.update_task(ROOT, task=args.get("task") or "", status=args.get("status") or "", agent=args.get("agent"), session_id=args.get("session_id"), summary=args.get("summary") or "", tests=args.get("tests"), issues=args.get("issues"), next_action=args.get("next_action") or ""))
        if name == "get_decisions":
            return _text_result(bridge.get_decisions(ROOT, limit=args.get("limit") or 10))
        if name == "record_decision":
            return _text_result(
                bridge.record_decision(
                    ROOT,
                    title=args.get("title") or "",
                    detail=args.get("detail") or "",
                    agent=args.get("agent"),
                )
            )
        if name == "request_handoff":
            return _text_result(
                bridge.request_handoff(
                    ROOT,
                    to_agent=args.get("to_agent") or "",
                    type=args.get("type") or "",
                    task=args.get("task") or "",
                    title=args.get("title") or "",
                    summary=args.get("summary") or "",
                    scope=args.get("scope"),
                    priority=args.get("priority") or "normal",
                    base_commit=args.get("base_commit"),
                    event_id=args.get("event_id"),
                    session_id=args.get("session_id"),
                )
            )
        if name == "get_handoffs":
            return _text_result(
                bridge.get_handoffs(
                    ROOT,
                    status=args.get("status"),
                    to_agent=args.get("to_agent"),
                    from_agent=args.get("from_agent"),
                    limit=args.get("limit"),
                    handoff_id=args.get("handoff_id"),
                )
            )
        if name == "accept_handoff":
            return _text_result(bridge.accept_handoff(ROOT, args.get("handoff_id") or ""))
        if name == "complete_handoff":
            return _text_result(
                bridge.complete_handoff(
                    ROOT,
                    handoff_id=args.get("handoff_id") or "",
                    summary=args.get("summary") or "",
                    outcome=args.get("outcome") or "",
                    findings=args.get("findings"),
                    tests=args.get("tests"),
                    recommended_action=args.get("recommended_action") or "",
                )
            )
        if name == "agent_registry":
            return _text_result(bridge.agent_registry(ROOT))
        if name == "cancel_handoff":
            return _text_result(
                bridge.cancel_handoff(
                    ROOT,
                    handoff_id=args.get("handoff_id") or "",
                    reason=args.get("reason") or "",
                )
            )
        return _err_result(f"Unknown tool: {name}")
    except Exception as exc:  # noqa: BLE001 — MCP must not crash the host
        return _err_result(f"project-bridge error: {type(exc).__name__}: {exc}")


# Read-only tools carry MCP annotations so clients can apply least-
# privilege approval policies (e.g. auto-approve reads, prompt on writes).
READ_ONLY_TOOLS = frozenset({
    "project_status", "recent_changes", "active_tasks", "get_tasks",
    "get_decisions", "get_handoffs", "agent_registry",
})


def _tool_listing(tool: dict[str, Any]) -> dict[str, Any]:
    listed = dict(tool)
    if tool["name"] in READ_ONLY_TOOLS:
        listed["annotations"] = {"readOnlyHint": True, "destructiveHint": False}
    else:
        listed["annotations"] = {"readOnlyHint": False}
    return listed


def handle(req: dict[str, Any]) -> dict[str, Any] | None:
    """Return a JSON-RPC response dict, or None for notifications."""
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params", {})

    if "id" not in req or method is None:
        return None

    # notifications
    if str(method).startswith("notifications/"):
        return None

    meta = params.get("_meta", {}) if isinstance(params, dict) else None
    if not isinstance(meta, dict) or (VERSION_KEY in meta and not isinstance(meta[VERSION_KEY], str)):
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "Invalid params"}}
    version = meta.get(VERSION_KEY)
    if version is not None and version != MODERN_PROTOCOL_VERSION:
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32022, "message": "Unsupported protocol version",
            "data": {"requested": version, "supported": SUPPORTED_VERSIONS},
        }}
    if (version or method == "server/discover") and (
        not version or not isinstance(meta.get("io.modelcontextprotocol/clientCapabilities"), dict)
    ):
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32602, "message": "Modern MCP requires protocolVersion and clientCapabilities in _meta",
        }}
    complete = {"resultType": "complete"} if version else {}
    if method == "server/discover":
        # Modern-revision discovery (2026-07-28): stateless, per-request _meta.
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "resultType": "complete",
                "supportedVersions": SUPPORTED_VERSIONS,
                "ttlMs": 0,
                "cacheScope": "private",
                "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
                "protocolVersion": MODERN_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
                "instructions": "Project Bridge: multi-agent coordination. Git is authoritative for code.",
            },
        }

    if method == "initialize":
        requested = params.get("protocolVersion")
        negotiated = requested if requested in LEGACY_PROTOCOL_VERSIONS else PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": complete}

    if method == "tools/list":
        listing = {"tools": [_tool_listing(tool) for tool in TOOLS]}
        if version:
            listing.update(complete, ttlMs=0, cacheScope="private")
        return {"jsonrpc": "2.0", "id": rid, "result": listing}

    if method == "tools/call":
        name = params.get("name") or ""
        args = params.get("arguments", {})
        if not isinstance(args, dict) or not any(tool["name"] == name for tool in TOOLS):
            return {"jsonrpc": "2.0", "id": rid, "error": {
                "code": -32602, "message": "Unknown tool or invalid arguments",
            }}
        result = {**complete, **call_tool(name, args)}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    # method not found
    return {
        "jsonrpc": "2.0",
        "id": rid,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    # Line-delimited JSON-RPC over stdio (MCP stdio transport)
    legacy_info = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(req, dict):
            continue
        params = req.get("params")
        params = params if isinstance(params, dict) else {}
        meta = params.get("_meta")
        modern = isinstance(meta, dict) and VERSION_KEY in meta
        client_info = legacy_info
        if modern or req.get("method") == "initialize":
            # Never attribute a stateless call to a previous client.
            client_info = None
            info = meta.get("io.modelcontextprotocol/clientInfo") if modern else params.get("clientInfo")
            if isinstance(info, dict) and isinstance(info.get("name"), str) and info["name"].strip():
                client_info = {"client_name": info["name"].strip()[:100],
                               "protocol_client_version": str(info.get("version") or "")[:100]}
            if not modern:
                legacy_info = client_info
        resp = handle(req)
        if resp is not None:
            if (not os.environ.get("PROJECT_BRIDGE_PROBE") and client_info
                    and client_info["client_name"] != "test-harness"
                    and req.get("method") == "tools/call" and not resp.get("result", {}).get("isError", True)):
                agent = bridge.detect_agent()
                if agent != "unknown":
                    try:
                        bridge.observe_adapter(ROOT, agent, "mcp", detail={**client_info,
                            "operation": str((req.get("params") or {}).get("name") or "")},
                            loaded_config_hash=LOADED_CONFIG_HASH, loaded_bridge_version=LOADED_BRIDGE_VERSION)
                    except Exception as exc:
                        resp = {"jsonrpc": "2.0", "id": req.get("id"), "result": _err_result(f"adapter receipt failed: {exc}")}
                        if modern:
                            resp["result"]["resultType"] = "complete"
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
