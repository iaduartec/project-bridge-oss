"""Project Bridge installer: init / integrate / uninstall for a target repo.

Design (carried over from the private kit, verified by its tests):
  - Existing user config is merged incrementally (marker-managed blocks for
    AGENTS.md / .gitignore / .codex/config.toml, key merges for JSON configs).
  - Project config (.agents/config/bridge.json) and runtime state
    (.agents/state/) are never overwritten.
  - Everything touched is backed up first to .agent-coordination-backup-*/.
  - Nothing is committed or pushed. Dry-run reports a plan without writing.

Two modes:
  - package mode (default): `bridge` console script on PATH serves MCP/CLI.
  - kit mode (--kit): engine files are copied into .agents/project-bridge/
    plus .agents/scripts/ wrappers, for offline/no-PyPI use (original model).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

BEGIN = "# >>> project-bridge >>>"
END = "# <<< project-bridge <<<"

KNOWN_INTEGRATIONS = ("codex", "opencode", "agy", "claude-code", "gemini-cli")


def _templates() -> Path:
    return Path(str(files("project_bridge") / "templates"))


def _read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _load_json(p: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def git_root(start: Path) -> Path | None:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(start), capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode == 0 and r.stdout.strip():
        return Path(r.stdout.strip())
    return None


def upsert_block(text: str, block: str) -> tuple[str, str]:
    """Insert or replace a marker-managed block. Returns (text, action)."""
    block = block.strip("\n") + "\n"
    has_begin, has_end = BEGIN in text, END in text
    if has_begin and has_end:
        i = text.index(BEGIN)
        j = text.index(END) + len(END)
        existing = text[i:j].strip("\n") + "\n"
        if existing == block:
            return text, "already-installed"
        return text[:i] + block + text[j:], "updated"
    if has_begin or has_end:
        return text, "conflict"
    sep = "" if (not text or text.endswith("\n")) else "\n"
    joiner = "" if not text else "\n"
    return text + sep + joiner + block, "added"


def remove_block(text: str) -> tuple[str, str]:
    if BEGIN not in text or END not in text:
        return text, "absent" if BEGIN not in text and END not in text else "conflict"
    i = text.index(BEGIN)
    j = text.index(END) + len(END)
    # Swallow one surrounding blank line / trailing newline left by insertion.
    tail = text[j:]
    if tail.startswith("\n"):
        tail = tail[1:]
    head = text[:i]
    if head.endswith("\n\n"):
        head = head[:-1]
    return head + tail, "removed"


class Plan:
    def __init__(self, dry_run: bool):
        self.dry_run = dry_run
        self.results: list[tuple[str, str]] = []
        self.writes: list[tuple[Path, str]] = []
        self.copies: list[tuple[Path, Path]] = []

    def write(self, path: Path, content: str, rel: str, action: str) -> None:
        self.results.append((rel, action))
        if action not in ("already-installed", "conflict") and not self.dry_run:
            self.writes.append((path, content))

    def copy(self, src: Path, dst: Path, rel: str, action: str) -> None:
        self.results.append((rel, action))
        if action not in ("already-installed", "conflict") and not self.dry_run:
            self.copies.append((src, dst))

    def apply(self, root: Path) -> Path | None:
        backup = _backup(root, [path for path, _ in self.writes] + [dst for _, dst in self.copies])
        for path, content in self.writes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        for src, dst in self.copies:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        return backup


def _backup(root: Path, targets: list[Path]) -> Path | None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    seen: set[Path] = set()
    files_touched = []
    for p in targets:
        if p.is_file() and p not in seen:
            seen.add(p)
            files_touched.append(p)
    if not files_touched:
        return None
    backup_dir = Path(tempfile.mkdtemp(prefix=f".agent-coordination-backup-{stamp}-", dir=root))
    manifest = []
    for p in files_touched:
        rel = p.relative_to(root)
        dst = backup_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        manifest.append(f"- {rel}")
    (backup_dir / "FILES.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    (backup_dir / "ROLLBACK.md").write_text(
        "# Rollback\n\nCopies of files as they were BEFORE the Project Bridge "
        "install that created this directory.\n\n"
        "```\ncp " + backup_dir.name + "/<path> <path>\n```\n\nFiles:\n"
        + "\n".join(manifest) + "\n",
        encoding="utf-8",
    )
    return backup_dir


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "project"


def _bridge_json_template(root: Path, enabled: set[str]) -> str:
    name = root.name
    project_id = f"{_slug(name)}-{uuid.uuid4().hex[:8]}"
    data = {
        "schema_version": 1,
        "project": {"id": project_id, "name": name, "agy_project_name": name},
        "agents": {a: {"enabled": a in enabled} for a in KNOWN_INTEGRATIONS},
        "bridge": {
            "recent_changes_default_limit": 5,
            "recent_changes_max_limit": 50,
            "status_max_changes": 5,
            "status_max_claims": 5,
            "status_max_decisions": 3,
            "status_max_bytes": 2048,
            "claim_ttl_seconds": 14400,
        },
    }
    return json.dumps(data, indent=2) + "\n"


def _mcp_command(kit: bool) -> dict[str, Any]:
    if kit:
        return {"command": "sh", "args": [
            "-c", 'exec "$(git rev-parse --show-toplevel)/.agents/scripts/bridge" mcp',
        ]}
    return {"command": "bridge", "args": ["mcp"]}


def _merge_json_config(plan: Plan, root: Path, rel: str, mutate) -> None:
    path = root / rel
    data = _load_json(path) if path.is_file() else {}
    if data is None:
        plan.results.append((rel, "conflict"))
        return
    before = json.dumps(data, sort_keys=True)
    mutate(data)
    after = json.dumps(data, sort_keys=True)
    if path.is_file() and before == after:
        plan.results.append((rel, "already-installed"))
        return
    action = "updated" if path.is_file() else "added"
    plan.write(path, json.dumps(data, indent=2) + "\n", rel, action)


def _install_managed_json(plan: Plan, root: Path, rel: str, content: str,
                          alternate: str | None = None) -> None:
    path = root / rel
    if not path.is_file():
        plan.write(path, content, rel, "added")
    elif _read_text(path) == content:
        plan.results.append((rel, "already-installed"))
    elif alternate is not None and _read_text(path) == alternate:
        plan.write(path, content, rel, "updated")
    else:
        plan.results.append((rel, "conflict"))


def _codex_files(kit: bool) -> tuple[str, str]:
    if kit:
        block = _read_text(_templates() / "codex_mcp.toml")
        hooks_content = _read_text(_templates() / "codex_hooks.json")
    else:
        block = (
            f"{BEGIN}\n# Project Bridge MCP (multi-agent coordination) — managed block\n"
            "# Git remains authoritative for code; Bridge stores coordination metadata only.\n"
            "[mcp_servers.project-bridge]\n"
            'command = "bridge"\n'
            'args = ["mcp"]\n'
            'env = { PROJECT_BRIDGE_AGENT = "codex" }\n'
            f"{END}\n"
        )
        hooks_content = json.dumps({
            "description": "Project Bridge multi-agent coordination hooks",
            "hooks": {
                "SessionStart": [{
                    "matcher": "startup|resume|clear",
                    "hooks": [{
                        "type": "command",
                        "command": "PROJECT_BRIDGE_AGENT=codex bridge context",
                        "timeout": 5, "additionalContextLimit": 1500,
                        "statusMessage": "Loading multi-agent project status",
                    }],
                }],
                "Stop": [{
                    "hooks": [{
                        "type": "command",
                        "command": "PROJECT_BRIDGE_AGENT=codex bridge auto-record",
                        "timeout": 10, "async": True,
                        "statusMessage": "Recording coordination snapshot",
                    }],
                }],
            },
        }, indent=2) + "\n"
    return block, hooks_content


def _integrate_codex(plan: Plan, root: Path, kit: bool) -> None:
    block, hooks_content = _codex_files(kit)
    path = root / ".codex/config.toml"
    new_text, action = upsert_block(_read_text(path), block)
    if action == "conflict":
        plan.results.append((".codex/config.toml", "conflict"))
    else:
        plan.write(path, new_text, ".codex/config.toml", action)
    _install_managed_json(plan, root, ".codex/hooks.json", hooks_content, _codex_files(not kit)[1])


def _integrate_opencode(plan: Plan, root: Path, kit: bool) -> None:
    def mutate(data):
        mcp = data.get("mcp") if isinstance(data.get("mcp"), dict) else {}
        servers = mcp.get("servers") if isinstance(mcp.get("servers"), dict) else {}
        if kit:
            servers["project-bridge"] = json.loads(
                _read_text(_templates() / "opencode_mcp.json"))["servers"]["project-bridge"]
        else:
            servers["project-bridge"] = {
                "type": "local",
                "command": ["bridge", "mcp"],
                "environment": {"PROJECT_BRIDGE_AGENT": "opencode"},
            }
        mcp.pop("project-bridge", None)  # migrate V1 flat shape in place
        mcp["servers"] = servers
        data["mcp"] = mcp

    _merge_json_config(plan, root, "opencode.json", mutate)
    src = _templates() / "opencode_plugin.ts"
    _install_managed_json(plan, root, ".opencode/plugins/project-bridge.ts", _read_text(src))


def _integrate_claude_code(plan: Plan, root: Path, kit: bool) -> None:
    # Project-scoped MCP config: .mcp.json at repo root (Claude Code docs).
    # Servers in .mcp.json start as "pending approval" until the user trusts
    # the workspace interactively; doctor reports this state honestly.
    def mutate(data):
        servers = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}
        entry = _mcp_command(kit)
        entry["env"] = {"PROJECT_BRIDGE_AGENT": "claude-code"}
        servers["project-bridge"] = entry
        data["mcpServers"] = servers

    _merge_json_config(plan, root, ".mcp.json", mutate)


def _integrate_gemini(plan: Plan, root: Path, kit: bool) -> None:
    # Project settings: .gemini/settings.json (Gemini CLI docs), top-level
    # mcpServers. Also point context at AGENTS.md when unset (documented way
    # to share the same instruction file across agents).
    def mutate(data):
        servers = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}
        entry = _mcp_command(kit)
        entry["env"] = {"PROJECT_BRIDGE_AGENT": "gemini-cli"}
        entry["trust"] = False
        servers["project-bridge"] = entry
        data["mcpServers"] = servers
        context = data.get("context") if isinstance(data.get("context"), dict) else {}
        context.setdefault("fileName", "AGENTS.md")
        data["context"] = context

    _merge_json_config(plan, root, ".gemini/settings.json", mutate)


def _agy_files(kit: bool) -> dict[str, str]:
    if kit:
        hooks_text = _read_text(_templates() / "agents_hooks.json")
        mcp_text = _read_text(_templates() / "plugin/mcp_config.json")
    else:
        mcp_cfg = {"mcpServers": {"project-bridge": {
            **_mcp_command(kit), "env": {"PROJECT_BRIDGE_AGENT": "agy"}}}}
        mcp_text = json.dumps(mcp_cfg, indent=2) + "\n"
        hooks = {
            "project-bridge-status": {
                "enabled": True,
                "PreInvocation": [{
                    "type": "command",
                    "command": "PROJECT_BRIDGE_AGENT=agy bridge agy-preinvocation",
                    "timeout": 10,
                }],
            },
            "project-bridge-autorecord": {
                "enabled": True,
                "Stop": [{
                    "type": "command",
                    "command": "PROJECT_BRIDGE_AGENT=agy bridge agy-stop",
                    "timeout": 10,
                }],
            },
        }
        hooks_text = json.dumps(hooks, indent=2) + "\n"
    files = {".agents/hooks.json": hooks_text, ".agents/mcp_config.json": mcp_text}
    files[".agents/plugins/project-bridge/plugin.json"] = _read_text(_templates() / "plugin/plugin.json")
    files[".agents/plugins/project-bridge/mcp_config.json"] = mcp_text
    return files


def _integrate_agy(plan: Plan, root: Path, kit: bool) -> None:
    alternate = _agy_files(not kit)
    for rel, content in _agy_files(kit).items():
        _install_managed_json(plan, root, rel, content, alternate[rel])


_INTEGRATORS = {
    "codex": _integrate_codex,
    "opencode": _integrate_opencode,
    "agy": _integrate_agy,
    "claude-code": _integrate_claude_code,
    "gemini-cli": _integrate_gemini,
}

_KIT_FILE_MAP = {
    "bridge.py": ".agents/project-bridge/bridge.py",
    "server.py": ".agents/project-bridge/server.py",
    "adapter.py": ".agents/project-bridge/adapter.py",
    "doctor.py": ".agents/project-bridge/doctor.py",
    "VERSION": ".agents/project-bridge/VERSION",
}


_KIT_SCRIPTS = ("bridge", "doctor", "status", "agy-project", "opencode-project", "lib.sh")


def _install_kit(plan: Plan, root: Path) -> None:
    pkg_dir = Path(str(files("project_bridge")))
    for src_name, dst_rel in _KIT_FILE_MAP.items():
        src = pkg_dir / src_name
        dst = root / dst_rel
        if src_name == "VERSION":
            if not src.is_file():
                # Synthesise from package version in kit mode.
                from . import bridge as _bridge
                plan.write(dst, _bridge.bridge_version() + "\n", dst_rel,
                           "already-installed" if dst.is_file() and _read_text(dst) == _bridge.bridge_version() + "\n" else "added")
                continue
        if not src.is_file():
            plan.results.append((dst_rel, "conflict"))
            continue
        action = "already-installed" if dst.is_file() and _read_text(dst) == _read_text(src) else (
            "updated" if dst.is_file() else "added")
        plan.copy(src, dst, dst_rel, action)
    for script in _KIT_SCRIPTS:
        src = _templates() / "scripts" / script
        dst_rel = f".agents/scripts/{script}"
        if not src.is_file():
            plan.results.append((dst_rel, "conflict"))
            continue
        dst = root / dst_rel
        action = "already-installed" if dst.is_file() and _read_text(dst) == _read_text(src) else (
            "updated" if dst.is_file() else "added")
        plan.copy(src, dst, dst_rel, action)


def _unsafe_path(root: Path, agents: set[str], kit: bool, shared: bool) -> Path | None:
    """Check all managed path components before reading, copying or deleting files."""
    paths = [".agents/config/bridge.json", ".agents/state/.gitkeep"]
    if shared:
        paths.extend(("AGENTS.md", ".gitignore"))
    agent_files = {
        "codex": (".codex/config.toml", ".codex/hooks.json"),
        "opencode": ("opencode.json", ".opencode/plugins/project-bridge.ts"),
        "claude-code": (".mcp.json",),
        "gemini-cli": (".gemini/settings.json",),
        "agy": (".agents/hooks.json", ".agents/mcp_config.json",
                ".agents/plugins/project-bridge/plugin.json", ".agents/plugins/project-bridge/mcp_config.json"),
    }
    for agent in sorted(agents):
        paths.extend(agent_files[agent])
    if kit:
        paths.extend(_KIT_FILE_MAP.values())
        paths.extend(f".agents/scripts/{script}" for script in _KIT_SCRIPTS)
    for rel in paths:
        path = root
        for part in Path(rel).parts:
            path = path / part
            if path.is_symlink() or path.resolve() != path:
                return path.relative_to(root)
    return None


def _enable_agents(root: Path, plan: Plan, agents: set[str], create: bool) -> None:
    cfg_rel = ".agents/config/bridge.json"
    cfg_path = root / cfg_rel
    if cfg_path.is_file():
        data = _load_json(cfg_path)
        if data is None or not isinstance(data.get("agents", {}), dict):
            plan.results.append((cfg_rel, "conflict"))
            return
        agents_cfg = data.get("agents") if isinstance(data.get("agents"), dict) else {}
        changed = False
        for a in agents:
            if not (isinstance(agents_cfg.get(a), dict) and agents_cfg[a].get("enabled") is True):
                agents_cfg[a] = {"enabled": True}
                changed = True
        if changed:
            data["agents"] = agents_cfg
            plan.write(cfg_path, json.dumps(data, indent=2) + "\n", cfg_rel, "updated")
        else:
            plan.results.append((cfg_rel, "already-installed"))
    elif create:
        plan.write(cfg_path, _bridge_json_template(root, agents), cfg_rel, "added")


def init_project(target: Path, agents: list[str] | None = None, kit: bool = False,
                 dry_run: bool = False) -> dict[str, Any]:
    root = git_root(target)
    if root is None:
        return {"ok": False, "error": f"not a git repository: {target}",
                "hint": "Run `git init` (and make a first commit) before installing."}
    root = root.resolve()
    selected = set(agents) if agents else {"codex", "opencode"}
    unknown = selected - set(_INTEGRATORS)
    if unknown:
        return {"ok": False, "error": f"unknown integration(s): {', '.join(sorted(unknown))}"}

    if unsafe := _unsafe_path(root, selected, kit, shared=True):
        return {"ok": False, "error": f"refusing symlink in managed path: {unsafe}"}
    plan = Plan(dry_run)
    if kit:
        _install_kit(plan, root)
    _enable_agents(root, plan, selected, create=True)

    state_keep = root / ".agents/state/.gitkeep"
    if not state_keep.is_file():
        plan.write(state_keep, "", ".agents/state/.gitkeep", "added")

    for rel, tpl_name in (("AGENTS.md", "agents_md_block.md"),
                          (".gitignore", "gitignore_block.txt")):
        path = root / rel
        new_text, action = upsert_block(_read_text(path), _read_text(_templates() / tpl_name))
        if action == "conflict":
            plan.results.append((rel, "conflict"))
        else:
            plan.write(path, new_text, rel, action)

    for agent in sorted(selected):
        _INTEGRATORS[agent](plan, root, kit)

    backup = None if dry_run else plan.apply(root)
    return {
        "ok": True,
        "root": str(root),
        "mode": "kit" if kit else "package",
        "integrations": sorted(selected),
        "dry_run": dry_run,
        "backup": str(backup.relative_to(root)) if backup else None,
        "files": [{"path": rel, "action": action} for rel, action in plan.results],
    }


def integrate_agent(target: Path, agent: str, dry_run: bool = False) -> dict[str, Any]:
    if agent not in _INTEGRATORS:
        return {"ok": False, "error": f"unknown integration: {agent}",
                "known": sorted(_INTEGRATORS)}
    root = git_root(target)
    if root is None:
        return {"ok": False, "error": f"not a git repository: {target}"}
    root = root.resolve()
    if unsafe := _unsafe_path(root, {agent}, kit=False, shared=False):
        return {"ok": False, "error": f"refusing symlink in managed path: {unsafe}"}
    plan = Plan(dry_run)
    _enable_agents(root, plan, {agent}, create=True)
    state_keep = root / ".agents/state/.gitkeep"
    if not state_keep.is_file():
        plan.write(state_keep, "", ".agents/state/.gitkeep", "added")
    _INTEGRATORS[agent](plan, root, kit=False)
    backup = None if dry_run else plan.apply(root)
    return {"ok": True, "root": str(root), "integration": agent, "dry_run": dry_run,
            "backup": str(backup.relative_to(root)) if backup else None,
            "files": [{"path": rel, "action": action} for rel, action in plan.results]}


def uninstall_project(target: Path, agent: str | None = None, purge_state: bool = False,
                      dry_run: bool = False) -> dict[str, Any]:
    root = git_root(target)
    if root is None:
        return {"ok": False, "error": f"not a git repository: {target}"}
    root = root.resolve()
    if agent is not None and agent not in _INTEGRATORS:
        return {"ok": False, "error": f"unknown integration: {agent}"}
    if agent is not None and purge_state:
        return {"ok": False, "error": "--purge-state applies to the whole project and cannot be used with --agent"}
    targets = [agent] if agent else list(_INTEGRATORS)
    if unsafe := _unsafe_path(root, set(targets), kit=agent is None, shared=agent is None):
        return {"ok": False, "error": f"refusing symlink in managed path: {unsafe}"}
    results: list[tuple[str, str]] = []
    writes: list[tuple[Path, str]] = []
    removals: list[Path] = []
    markers = [] if agent else ["AGENTS.md", ".gitignore"]
    if agent in (None, "codex"):
        markers.append(".codex/config.toml")
    for rel in markers:
        path = root / rel
        if not path.is_file():
            continue
        new_text, action = remove_block(_read_text(path))
        results.append((rel, action))
        if rel == ".gitignore" and action == "removed":
            # Backups and retained state remain private after uninstall.
            for rule in (".agent-coordination-backup-*/", ".agents/state/"):
                if rule not in new_text.splitlines():
                    new_text = new_text.rstrip("\n") + "\n" + rule + "\n"
        if action == "removed" and not dry_run:
            writes.append((path, new_text))

    # JSON config entries
    def drop_json(rel: str, drop):
        path = root / rel
        if not path.is_file():
            return
        data = _load_json(path)
        if data is None:
            results.append((rel, "conflict"))
            return
        before = json.dumps(data, sort_keys=True)
        drop(data)
        if json.dumps(data, sort_keys=True) == before:
            results.append((rel, "already-installed"))
            return
        results.append((rel, "removed"))
        if not dry_run:
            writes.append((path, json.dumps(data, indent=2) + "\n"))

    def drop_mcp_servers(data):
        servers = data.get("mcpServers")
        if isinstance(servers, dict):
            servers.pop("project-bridge", None)

    def drop_opencode(data):
        mcp = data.get("mcp")
        if isinstance(mcp, dict):
            servers = mcp.get("servers")
            if isinstance(servers, dict):
                servers.pop("project-bridge", None)

    if "claude-code" in targets:
        drop_json(".mcp.json", drop_mcp_servers)
    if "gemini-cli" in targets:
        drop_json(".gemini/settings.json", drop_mcp_servers)
    if "opencode" in targets:
        drop_json("opencode.json", drop_opencode)

    # Only remove exact shipped files. Keep locally modified hooks and plugins.
    def remove_managed(rel, *versions):
        path = root / rel
        if path.is_file():
            if _read_text(path) in versions:
                removals.append(path)
                results.append((rel, "removed"))
            else:
                results.append((rel, "conflict"))

    if "opencode" in targets:
        remove_managed(".opencode/plugins/project-bridge.ts", _read_text(_templates() / "opencode_plugin.ts"))
    if "codex" in targets:
        remove_managed(".codex/hooks.json", _codex_files(False)[1], _codex_files(True)[1])
    if "agy" in targets:
        kit_files = _agy_files(True)
        for rel, content in _agy_files(False).items():
            remove_managed(rel, content, kit_files[rel])

    # Disable agents in bridge.json (config/state preserved unless purged).
    cfg_path = root / ".agents/config/bridge.json"
    if cfg_path.is_file() and agent:
        data = _load_json(cfg_path)
        if data is None or not isinstance(data.get("agents", {}), dict):
            results.append((".agents/config/bridge.json", "conflict"))
        elif agent in data.get("agents", {}):
            data["agents"][agent] = {"enabled": False}
            results.append((".agents/config/bridge.json", "removed"))
            if not dry_run:
                writes.append((cfg_path, json.dumps(data, indent=2) + "\n"))

    removed_kit = []
    if agent is None:
        from . import bridge

        pkg_dir = Path(str(files("project_bridge")))
        for src_name, dst_rel in _KIT_FILE_MAP.items():
            src = pkg_dir / src_name
            content = (bridge.bridge_version() + "\n" if src_name == "VERSION" and not src.is_file()
                       else _read_text(src))
            remove_managed(dst_rel, content)
        for script in _KIT_SCRIPTS:
            remove_managed(f".agents/scripts/{script}", _read_text(_templates() / "scripts" / script))
    state_dir = root / ".agents/state"
    purge = purge_state and state_dir.is_dir()
    if purge:
        results.append((".agents/state/", "purged"))

    backup = None
    if not dry_run:
        backup = _backup(root, [path for path, _ in writes] + removals)
        for path, content in writes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        for path in removals:
            path.unlink()
            rel = path.relative_to(root).as_posix()
            if rel.startswith((".agents/project-bridge/", ".agents/scripts/")):
                removed_kit.append(rel)
        if purge:
            shutil.rmtree(state_dir)
            removed_kit.append(".agents/state/ (purged)")

    return {"ok": True, "root": str(root), "agent": agent, "dry_run": dry_run,
            "backup": str(backup.relative_to(root)) if backup else None,
            "files": [{"path": rel, "action": a} for rel, a in results],
            "removed_kit_files": removed_kit,
            "state_purged": bool(purge and not dry_run)}
