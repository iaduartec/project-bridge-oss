#!/usr/bin/env python3
"""Small lifecycle adapter. Read identity fields only; never persist hook payloads."""
import json
import hashlib
import os
import sys
from pathlib import Path

try:
    from . import bridge  # package mode
except ImportError:  # kit-copy mode: flat files, script dir on sys.path
    import bridge  # noqa: E402


def main():
    agent, component = sys.argv[1:3]
    if not bridge.is_handoff_agent(agent):
        raise ValueError("unknown client")
    payload = {}
    if not sys.stdin.isatty():
        raw = sys.stdin.read(262145)
        if len(raw) > 262144:
            raise ValueError("hook payload exceeds limit")
        if raw.strip():
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("hook payload must be an object")
    sid = (payload.get("session_id") or payload.get("sessionId")
           or payload.get("conversationId") or payload.get("conversation_id")
           or os.environ.get("PROJECT_BRIDGE_SESSION_ID"))
    if sid:
        os.environ["PROJECT_BRIDGE_SESSION_ID"] = str(sid)
    # A lifecycle hook belongs to the workspace containing this adapter.
    # Kit-copy mode: this file lives at <root>/.agents/project-bridge/adapter.py
    # and an inherited PROJECT_BRIDGE_ROOT must never redirect its writes.
    # Package mode: fall back to normal repo discovery (git toplevel from cwd).
    _candidate = Path(__file__).resolve().parents[2]
    if (_candidate / ".agents" / "project-bridge" / "adapter.py").is_file():
        root = _candidate
    else:
        root = bridge.repo_root()
    os.environ["PROJECT_BRIDGE_ROOT"] = str(root)
    os.environ["PROJECT_BRIDGE_AGENT"] = agent
    if agent == "opencode" and component in {"plugin", "idle"}:
        expected = os.environ.get("PROJECT_BRIDGE_PLUGIN_HASH")
        source = root / ".opencode/plugins/project-bridge.ts"
        if not expected or hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise RuntimeError("plugin source changed; reload this workspace adapter")
    if component in {"stop", "idle", "cli_stop"}:
        result = bridge.record_change(root, agent=agent, auto=True)
        if result.get("error"):
            raise RuntimeError(result["error"])
    elif component in {"start", "preinvocation"}:
        status = bridge.compact_status_text(root)
    elif component != "plugin":
        raise ValueError("unknown lifecycle event")
    digest = os.environ.get("PROJECT_BRIDGE_LOADED_CONFIG_HASH") or bridge.adapter_config_hash(root, agent)
    version = os.environ.get("PROJECT_BRIDGE_LOADED_VERSION") or bridge.bridge_version()
    # Probes and test harnesses set PROJECT_BRIDGE_PROBE. Their runs must not
    # certify a client operation (same rule as the MCP receipt path).
    if not os.environ.get("PROJECT_BRIDGE_PROBE"):
        bridge.observe_adapter(root, agent, component, session_id=sid,
                               loaded_config_hash=digest, loaded_bridge_version=version)
    if component == "plugin":
        print(json.dumps({"config_hash": digest, "bridge_version": version}))
    if component in {"start", "preinvocation"}:
        if agent == "agy":
            print(json.dumps({"injectSteps": [{"ephemeralMessage": status}]}))
        else:
            print(status)
    elif agent in {"codex", "agy"}:
        # Codex Stop / AGY Stop require hook result JSON, never Bridge results.
        print("{}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No exception payload: hook input might contain private material.
        print(f"project-bridge adapter failed ({type(exc).__name__}); run bridge doctor", file=sys.stderr)
        sys.exit(1)
