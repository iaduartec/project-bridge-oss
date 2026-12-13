#!/usr/bin/env python3
"""Project Bridge domain logic — coordination metadata only.

Git is authoritative for code state. This module stores:
  - changes (who/what/when + optional agent-declared metadata)
  - claims  (advisory task locks with TTL)
  - decisions (short durable technical decisions)
  - handoffs (small structured work items between known agents)

Never stores: secrets, prompts, full chat, file contents.

Portable by design: the repository root is discovered at runtime
(PROJECT_BRIDGE_ROOT env -> module location -> git toplevel -> walk-up),
never hardcoded.
"""

from __future__ import annotations

import json
import hashlib
from functools import lru_cache
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

PROJECT_BRIDGE_VERSION = "0.1.0b1"
SCHEMA_VERSION = 4

# Agent identities are slugs. The known set below ships with first-class
# integrations; any other well-formed slug (e.g. "aider", "cline") is accepted
# as a custom agent so new clients need no schema change (see schema v4).
KNOWN_AGENTS = {"codex", "opencode", "agy", "claude-code", "gemini-cli"}
VALID_AGENTS = KNOWN_AGENTS | {"unknown"}
VALID_HANDOFF_AGENTS = KNOWN_AGENTS
AGENT_SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{0,29}$")
AGENT_BINARIES = {
    "codex": "codex",
    "opencode": "opencode",
    "agy": "agy",
    "claude-code": "claude",
    "gemini-cli": "gemini",
}


def is_valid_agent_id(value: Any) -> bool:
    return isinstance(value, str) and bool(AGENT_SLUG_RE.fullmatch(value.strip().lower()))


def is_handoff_agent(value: Any) -> bool:
    """Handoff participants: known agents plus custom slugs, never 'unknown'."""
    return is_valid_agent_id(value) and str(value).strip().lower() != "unknown"
HANDOFF_TYPES = {"review", "implement", "investigate", "test", "second_opinion"}
HANDOFF_STATUSES = {"pending", "accepted", "in_progress", "completed", "declined", "cancelled"}
HANDOFF_SEVERITIES = {"critical", "high", "medium", "low", "info"}
HANDOFF_PRIORITIES = {"low", "normal", "high"}
HANDOFF_TRANSITIONS = {
    "pending": {"accepted", "declined", "cancelled"},
    "accepted": {"in_progress", "completed", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": set(),
    "declined": set(),
    "cancelled": set(),
}
SECRET_KEY_RE = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|credential|authorization|cookie|private[_-]?key)",
    re.I,
)
SECRET_VALUE_RE = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|(?i:Bearer)\s+[^\s,;]+|-----BEGIN[A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9_\-]{12,}|xox[baprs]-[A-Za-z0-9-]{12,})"
)
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|credential|authorization|cookie|private[_-]?key)\s*[:=]\s*([^\s,;]+)"
)

_FLAT_KEYS = (
    "claim_ttl_seconds",
    "recent_changes_default_limit",
    "recent_changes_max_limit",
    "status_max_changes",
    "status_max_claims",
    "status_max_decisions",
    "status_max_bytes",
    "handoff_default_limit",
    "handoff_max_limit",
)

_DEFAULT_CONFIG: dict[str, Any] = {
    "claim_ttl_seconds": 14400,
    "recent_changes_default_limit": 5,
    "recent_changes_max_limit": 50,
    "status_max_changes": 5,
    "status_max_claims": 5,
    "status_max_decisions": 3,
    "status_max_bytes": 2048,
    "handoff_default_limit": 5,
    "handoff_max_limit": 50,
}


def _bridge_root_from_file() -> Path | None:
    """Locate the repo root from this module's location: <root>/.agents/project-bridge/bridge.py"""
    try:
        here = Path(__file__).resolve()
    except OSError:
        return None
    candidate = here.parent.parent.parent
    if (candidate / ".agents" / "project-bridge" / "bridge.py").is_file():
        return candidate
    return None


def repo_root(start: Path | None = None) -> Path:
    """Resolve the repository root, independent of the process CWD.

    Priority:
      1. PROJECT_BRIDGE_ROOT (explicit override, must be an existing dir)
      2. location of this module (<root>/.agents/project-bridge/bridge.py)
      3. `git rev-parse --show-toplevel` from the start dir
      4. walk up looking for .git
      5. the start dir
    """
    env_root = os.environ.get("PROJECT_BRIDGE_ROOT")
    if env_root:
        ep = Path(env_root).expanduser()
        if ep.is_dir():
            return ep.resolve()

    from_file = _bridge_root_from_file()
    if from_file is not None:
        return from_file

    p = (start or Path.cwd()).resolve()
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(p),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        root = Path(out.strip())
        if root.is_dir():
            return root
    except (subprocess.CalledProcessError, OSError):
        pass

    cur = p
    for _ in range(16):
        if (cur / ".git").exists():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return p


def load_config(root: Path) -> dict[str, Any]:
    """Load .agents/config/bridge.json.

    Supports the current nested schema (schema_version 1) and the legacy flat
    layout, so an in-place upgrade never breaks the running bridge.
    """
    cfg: dict[str, Any] = dict(_DEFAULT_CONFIG)
    cfg["project_name"] = root.name
    cfg["project_id"] = root.name
    cfg["agy_project_name"] = root.name
    cfg["schema_version"] = SCHEMA_VERSION
    cfg["disabled_agents"] = []

    cfg_path = root / ".agents" / "config" / "bridge.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
        if isinstance(data, dict):
            bridge_section = data.get("bridge") if isinstance(data.get("bridge"), dict) else {}
            for key in _FLAT_KEYS:
                if key in bridge_section:
                    cfg[key] = bridge_section[key]
                elif key in data:  # legacy flat layout
                    cfg[key] = data[key]
            project = data.get("project") if isinstance(data.get("project"), dict) else {}
            name = project.get("name")
            if isinstance(name, str) and name.strip():
                cfg["project_name"] = name.strip()
            project_id = project.get("id")
            cfg["project_id"] = project_id.strip() if isinstance(project_id, str) and project_id.strip() else cfg["project_name"]
            agy_name = project.get("agy_project_name")
            if isinstance(agy_name, str) and agy_name.strip():
                cfg["agy_project_name"] = agy_name.strip()
            if isinstance(data.get("schema_version"), int):
                cfg["schema_version"] = data["schema_version"]
            agents = data.get("agents") if isinstance(data.get("agents"), dict) else {}
            disabled = [
                key
                for key, value in agents.items()
                if isinstance(value, dict) and value.get("enabled") is False
            ]
            cfg["disabled_agents"] = disabled
    return cfg


def bridge_version() -> str:
    try:
        from importlib.metadata import version as _pkg_version

        value = _pkg_version("project-bridge-oss").strip()
        if value:
            return value
    except Exception:  # noqa: BLE001 - kit-copy mode has no package metadata
        pass
    vf = Path(__file__).resolve().parent / "VERSION"
    if vf.is_file():
        try:
            value = vf.read_text(encoding="utf-8").strip()
            if value:
                return value
        except OSError:
            pass
    return PROJECT_BRIDGE_VERSION


def detect_agent(explicit: str | None = None) -> str:
    if explicit:
        a = explicit.strip().lower()
        if a in VALID_AGENTS or is_valid_agent_id(a):
            return a
    env_a = (os.environ.get("PROJECT_BRIDGE_AGENT") or "").strip().lower()
    if env_a in VALID_AGENTS or is_valid_agent_id(env_a):
        return env_a
    if os.environ.get("CODEX_SANDBOX") or os.environ.get("CODEX_HOME") or os.environ.get("CODEX_THREAD_ID"):
        return "codex"
    if os.environ.get("OPENCODE") or os.environ.get("OPENCODE_SESSION_ID") or os.environ.get("OPENCODE_AGENT"):
        return "opencode"
    if (
        os.environ.get("AGY_CLI")
        or os.environ.get("ANTIGRAVITY")
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
    ):
        return "agy"
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "claude-code"
    if os.environ.get("GEMINI_SESSION_ID") or os.environ.get("GEMINI_CLI"):
        return "gemini-cli"
    try:
        pid = os.getppid()
        for _ in range(4):
            if pid <= 1:
                break
            comm_path = Path(f"/proc/{pid}/comm")
            if comm_path.is_file():
                comm = comm_path.read_text(encoding="utf-8", errors="ignore").strip().lower()
                if "codex" in comm:
                    return "codex"
                if "opencode" in comm:
                    return "opencode"
                if comm in {"agy", "antigravity"} or "antigravity" in comm:
                    return "agy"
                if comm == "claude" or comm.startswith("claude"):
                    return "claude-code"
                if comm == "gemini" or comm.startswith("gemini"):
                    return "gemini-cli"
            stat = Path(f"/proc/{pid}/stat")
            if not stat.is_file():
                break
            raw = stat.read_text(encoding="utf-8", errors="ignore")
            rparen = raw.rfind(")")
            if rparen == -1:
                break
            fields = raw[rparen + 2 :].split()
            if len(fields) < 2:
                break
            pid = int(fields[1])
    except (OSError, ValueError):
        pass
    return "unknown"


def _db_path(root: Path) -> Path:
    d = root / ".agents" / "state"
    path = d / "project-bridge.sqlite"
    for entry in (d.parent, d):
        if entry.is_symlink() or entry.resolve() != root.resolve() / entry.relative_to(root):
            raise ValueError("Bridge state must stay inside the project without linked paths")
    for suffix in ("", "-wal", "-shm", "-journal", f".pre-v{SCHEMA_VERSION}.bak"):
        if path.with_name(path.name + suffix).is_symlink():
            raise ValueError("Bridge database and sidecars must not be symbolic links")
    d.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        # State holds coordination summaries; keep its directory owner-only.
        # (The .agents parent is shared with other tools and left alone.)
        try:
            d.chmod(0o700)
        except OSError:
            pass
    return path


def _chmod_private(path: Path) -> None:
    if os.name == "posix":
        try:
            path.chmod(0o600)
        except OSError:
            pass


def connect(root: Path) -> sqlite3.Connection:
    path = _db_path(root)
    if os.name == "posix" and not path.exists():
        # Create the ledger with owner-only permissions from the first byte,
        # before SQLite opens it (no world-readable window on new databases).
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        os.close(fd)
    for attempt in range(3):
        conn = sqlite3.connect(str(path), timeout=5.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            # SQLite's backup API includes committed WAL pages, unlike a file copy.
            row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='schema_version'").fetchone()
            if row:
                version_row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
                if version_row and int(version_row[0]) < SCHEMA_VERSION:
                    backup_path = path.with_name(path.name + f".pre-v{SCHEMA_VERSION}.bak")
                    if not backup_path.exists():
                        backup_conn = sqlite3.connect(str(backup_path))
                        try:
                            conn.backup(backup_conn)
                        finally:
                            backup_conn.close()
                    _chmod_private(backup_path)
            _migrate(conn)
            # Tighten permissions on the ledger and its WAL/SHM sidecars,
            # including databases created by older versions (which may
            # have been created world-readable), on every open.
            _chmod_private(path)
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = path.with_name(path.name + suffix)
                if sidecar.exists():
                    _chmod_private(sidecar)
            return conn
        except sqlite3.OperationalError as exc:
            conn.close()
            if "locked" not in str(exc).lower() or attempt == 2:
                raise
            time.sleep(0.05 * (attempt + 1))
        except Exception:
            conn.close()
            raise
    raise RuntimeError("unreachable")


def _migrate(conn: sqlite3.Connection) -> None:
    # SQLite DDL is transactional, but executescript() implicitly commits. Keep
    # migration statements explicit so a failed schema-1 -> schema-2 upgrade
    # leaves the old database usable.
    #
    # Schema v4 rebuilds handoffs/handoff_results without CHECK constraints on
    # agent ids (validation lives in Python: known agents + custom slugs).
    # Rebuilding parent/child tables requires foreign_keys OFF, which is a
    # no-op inside a transaction, so it must be set before BEGIN IMMEDIATE.
    _rebuild_handoffs_v4 = False
    try:
        has_handoffs = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='handoffs'"
        ).fetchone()
        if has_handoffs:
            has_v = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'"
            ).fetchone()
            ver = 0
            if has_v:
                row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
                ver = int(row[0]) if row else 0
            _rebuild_handoffs_v4 = ver < 4
        if _rebuild_handoffs_v4:
            conn.execute("PRAGMA foreign_keys=OFF;")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        current = int(row[0]) if row else 1
        if current > SCHEMA_VERSION:
            raise RuntimeError(f"unsupported schema version: {current}")

        conn.execute(
            """CREATE TABLE IF NOT EXISTS changes (
              id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
              timestamp TEXT NOT NULL, task TEXT, summary TEXT, files TEXT,
              tests TEXT, decisions TEXT, issues TEXT, next_action TEXT,
              git_head TEXT, branch TEXT, auto INTEGER DEFAULT 0)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS claims (
              id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
              task TEXT NOT NULL, scope TEXT, created_at TEXT NOT NULL,
              expires_at TEXT NOT NULL, released INTEGER DEFAULT 0)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS decisions (
              id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
              timestamp TEXT NOT NULL, title TEXT NOT NULL, detail TEXT,
              git_head TEXT, branch TEXT)"""
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_changes_ts ON changes(timestamp DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_claims_active ON claims(released, expires_at)")

        if current < 2:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS handoffs (
                  id TEXT PRIMARY KEY, from_agent TEXT NOT NULL, to_agent TEXT NOT NULL,
                  type TEXT NOT NULL, task TEXT NOT NULL, title TEXT NOT NULL,
                  summary TEXT NOT NULL, scope TEXT NOT NULL, priority TEXT NOT NULL,
                  source_branch TEXT NOT NULL, source_head TEXT NOT NULL,
                  base_commit TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL, acknowledged_at TEXT,
                  CHECK (status IN ('pending','accepted','in_progress','completed','declined','cancelled')),
                  CHECK (type IN ('review','implement','investigate','test','second_opinion'))
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS handoff_results (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, handoff_id TEXT NOT NULL UNIQUE,
                  completed_by TEXT NOT NULL, summary TEXT NOT NULL, outcome TEXT NOT NULL,
                  findings TEXT NOT NULL, tests TEXT NOT NULL, recommended_action TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  FOREIGN KEY (handoff_id) REFERENCES handoffs(id) ON DELETE CASCADE
                )"""
            )
            conn.execute("CREATE TABLE IF NOT EXISTS handoff_sequence (next_id INTEGER NOT NULL)")
            if conn.execute("SELECT 1 FROM handoff_sequence LIMIT 1").fetchone() is None:
                conn.execute("INSERT INTO handoff_sequence (next_id) VALUES (1)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_to_status ON handoffs(to_agent, status, updated_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_from_status ON handoffs(from_agent, status, updated_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_updated ON handoffs(updated_at DESC)")
            conn.execute("UPDATE schema_version SET version = 2")
            if row is None:
                conn.execute("INSERT INTO schema_version (version) VALUES (2)")
        if current < 3:
            for table, columns in {
                "changes": ("event_id TEXT", "session_id TEXT", "project_id TEXT", "worktree TEXT", "revision TEXT"),
                "claims": ("session_id TEXT", "project_id TEXT", "branch TEXT", "worktree TEXT", "base_revision TEXT"),
                "handoffs": ("event_id TEXT", "session_id TEXT", "project_id TEXT"),
            }.items():
                existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
                for column in columns:
                    if column.split()[0] not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_changes_event ON changes(project_id,event_id) WHERE event_id IS NOT NULL")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_handoffs_event ON handoffs(project_id,event_id) WHERE event_id IS NOT NULL")
            conn.execute("""CREATE TABLE IF NOT EXISTS task_outcomes (
                task TEXT PRIMARY KEY, claim_id INTEGER, status TEXT NOT NULL,
                agent TEXT NOT NULL, session_id TEXT NOT NULL, summary TEXT NOT NULL,
                tests TEXT NOT NULL, issues TEXT NOT NULL, next_action TEXT NOT NULL,
                revision TEXT NOT NULL, verified_revision TEXT, updated_at TEXT NOT NULL,
                CHECK(status IN ('active','blocked','declared_completed','verified'))
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS adapter_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
                component TEXT NOT NULL, session_id TEXT NOT NULL,
                observed_at TEXT NOT NULL, bridge_version TEXT NOT NULL,
                config_hash TEXT NOT NULL, git_head TEXT NOT NULL,
                detail TEXT NOT NULL
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_observations ON adapter_observations(agent,component,id DESC)")
            conn.execute("UPDATE schema_version SET version=3")
        if current < 4:
            if _rebuild_handoffs_v4:
                # Copy into unconstrained tables, swap names (FK text follows
                # the rename), then restore indexes. Runs with FK OFF.
                conn.execute(
                    """CREATE TABLE handoffs_new (
                      id TEXT PRIMARY KEY, from_agent TEXT NOT NULL, to_agent TEXT NOT NULL,
                      type TEXT NOT NULL, task TEXT NOT NULL, title TEXT NOT NULL,
                      summary TEXT NOT NULL, scope TEXT NOT NULL, priority TEXT NOT NULL,
                      source_branch TEXT NOT NULL, source_head TEXT NOT NULL,
                      base_commit TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL,
                      updated_at TEXT NOT NULL, acknowledged_at TEXT,
                      event_id TEXT, session_id TEXT, project_id TEXT,
                      CHECK (status IN ('pending','accepted','in_progress','completed','declined','cancelled')),
                      CHECK (type IN ('review','implement','investigate','test','second_opinion'))
                    )"""
                )
                conn.execute(
                    """CREATE TABLE handoff_results_new (
                      id INTEGER PRIMARY KEY AUTOINCREMENT, handoff_id TEXT NOT NULL UNIQUE,
                      completed_by TEXT NOT NULL, summary TEXT NOT NULL, outcome TEXT NOT NULL,
                      findings TEXT NOT NULL, tests TEXT NOT NULL, recommended_action TEXT NOT NULL,
                      created_at TEXT NOT NULL,
                      FOREIGN KEY (handoff_id) REFERENCES handoffs_new(id) ON DELETE CASCADE
                    )"""
                )
                conn.execute(
                    "INSERT INTO handoffs_new SELECT id,from_agent,to_agent,type,task,title,summary,"
                    "scope,priority,source_branch,source_head,base_commit,status,created_at,updated_at,"
                    "acknowledged_at,event_id,session_id,project_id FROM handoffs"
                )
                conn.execute(
                    "INSERT INTO handoff_results_new SELECT id,handoff_id,completed_by,summary,outcome,"
                    "findings,tests,recommended_action,created_at FROM handoff_results"
                )
                conn.execute("DROP TABLE handoff_results")
                conn.execute("DROP TABLE handoffs")
                conn.execute("ALTER TABLE handoffs_new RENAME TO handoffs")
                conn.execute("ALTER TABLE handoff_results_new RENAME TO handoff_results")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_to_status ON handoffs(to_agent, status, updated_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_from_status ON handoffs(from_agent, status, updated_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_handoffs_updated ON handoffs(updated_at DESC)")
                conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_handoffs_event ON handoffs(project_id,event_id) WHERE event_id IS NOT NULL")
            conn.execute("UPDATE schema_version SET version=4")
        elif row is None:
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
        conn.commit()
        if _rebuild_handoffs_v4:
            conn.execute("PRAGMA foreign_keys=ON;")
    except Exception:
        conn.rollback()
        raise


def db_schema_version(root: Path) -> int:
    conn = connect(root)
    try:
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        return int(row[0]) if row else SCHEMA_VERSION
    finally:
        conn.close()


def _agy_projects_dir() -> Path:
    override = os.environ.get("AGY_PROJECTS_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".gemini" / "config" / "projects"


def agy_project_name(root: Path, cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg or load_config(root)
    return str(cfg.get("agy_project_name") or cfg.get("project_name") or root.name)


def ensure_agy_binding(root: Path, name: str | None = None) -> dict[str, Any]:
    """Ensure ~/.gemini/config/projects has a binding for this repo.

    AGY only loads workspace customizations (hooks + plugin MCP) for a bound
    project. This makes `agy-project` transparent instead of requiring a manual
    `agy --new-project` per machine.
    """
    root = root.resolve()
    name = name or agy_project_name(root)
    folder_uri = "file://" + str(root)
    projects_dir = _agy_projects_dir()
    try:
        projects_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "error": f"cannot create {projects_dir}: {exc}"}

    for path in sorted(projects_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(data, dict) or data.get("name") != name:
            continue
        resources = data.setdefault("projectResources", {})
        if not isinstance(resources, dict):
            resources = {}
            data["projectResources"] = resources
        entries = resources.setdefault("resources", [])
        if not isinstance(entries, list):
            entries = []
            resources["resources"] = entries
        uris = [r.get("folderUri") for r in entries if isinstance(r, dict)]
        if folder_uri in uris:
            return {"ok": True, "action": "already-bound", "name": name, "file": str(path)}
        entries.append({"folderUri": folder_uri})
        try:
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as exc:
            return {"ok": False, "error": f"cannot update {path}: {exc}"}
        return {"ok": True, "action": "updated", "name": name, "file": str(path)}

    project_id = str(uuid.uuid4())
    payload = {
        "id": project_id,
        "name": name,
        "projectResources": {"resources": [{"folderUri": folder_uri}]},
    }
    out = projects_dir / f"{project_id}.json"
    try:
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "error": f"cannot write {out}: {exc}"}
    return {"ok": True, "action": "created", "name": name, "file": str(out)}


def _iso(ts: float | None = None) -> str:
    t = ts if ts is not None else time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def session_identity(agent: str, explicit: str | None = None) -> str:
    """Use a client session where supplied; preserve old agent-only callers."""
    candidates = {
        "codex": ("CODEX_THREAD_ID",),
        "opencode": ("OPENCODE_SESSION_ID",),
        "agy": ("ANTIGRAVITY_CONVERSATION_ID", "AGY_SESSION_ID"),
        "claude-code": ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID"),
        "gemini-cli": ("GEMINI_SESSION_ID", "GEMINI_CLI_SESSION_ID"),
    }
    value = explicit or os.environ.get("PROJECT_BRIDGE_SESSION_ID")
    for key in candidates.get(agent, ()):
        value = value or os.environ.get(key)
    return _sanitize_str(value, 200) if value else f"legacy:{agent}"


def revision_fingerprint(root: Path) -> str:
    """Fingerprint HEAD and local edits; a verification becomes stale on change."""
    digest = hashlib.sha256()
    digest.update(_git_required(root, "rev-parse", "--verify", "HEAD"))
    digest.update(_git_required(root, "diff", "HEAD", "--binary"))
    untracked = _git_required(root, "ls-files", "--others", "--exclude-standard", "-z").decode("utf-8", errors="surrogateescape")
    for rel in sorted(filter(None, untracked.split("\0"))):
        # Runtime coordination state must not invalidate source verification.
        if rel.startswith(".agents/state/"):
            continue
        safe = safe_repo_path(root, rel)
        if not safe:
            continue
        path = root / safe
        if path.is_file():
            digest.update(rel.encode("utf-8", errors="surrogateescape"))
            try:
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(65536), b""):
                        digest.update(chunk)
            except OSError as exc:
                raise RuntimeError("source revision unreadable") from exc
    return digest.hexdigest()


def _git_required(root: Path, *args: str) -> bytes:
    try:
        return subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=15).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Git revision unavailable") from exc


def config_hash(root: Path) -> str:
    path = root / ".agents" / "config" / "bridge.json"
    return hashlib.sha256(path.read_bytes() if path.is_file() else b"").hexdigest()


@lru_cache(maxsize=32)
def client_runtime_version(agent: str) -> str:
    binary = AGENT_BINARIES.get(agent, agent if is_valid_agent_id(agent) else None)
    if not binary:
        return "unavailable"
    try:
        result = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=3)
        if result.returncode == 0:
            return _sanitize_str((result.stdout or result.stderr).splitlines()[0], 80)
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    return "unavailable"


def adapter_config_hash(root: Path, agent: str) -> str:
    """Hash the workspace adapter implementation/configuration, not runtime state."""
    digest = hashlib.sha256()
    candidates = [
        root / ".agents" / "config" / "bridge.json",
        root / ".agents" / "project-bridge" / "bridge.py",
        root / ".agents" / "project-bridge" / "server.py",
        root / ".agents" / "project-bridge" / "adapter.py",
        root / ".agents" / "project-bridge" / "VERSION",
        root / ".agents" / "hooks.json",
    ]
    if agent == "opencode":
        candidates.append(root / ".opencode" / "plugins" / "project-bridge.ts")
        candidates.append(root / "opencode.json")
        # Per-machine resolution (package mode): a resolution change must
        # invalidate receipts minted under the previous installation.
        candidates.append(root / ".opencode" / "opencode.json")
        candidates.append(root / ".agents" / "config" / "local.json")
    if agent == "codex":
        candidates.extend([root / ".codex" / "hooks.json", root / ".codex" / "config.toml",
                           root / ".agents" / "config" / "local.json"])
    if agent == "agy":
        candidates.extend((root / ".agents" / "plugins" / "project-bridge").glob("*.json"))
        candidates.append(root / ".agents" / "mcp_config.json")
    for directory in (root / ".agents" / "hooks", root / ".agents" / "scripts"):
        if directory.is_dir():
            candidates.extend(p for p in directory.iterdir() if p.is_file())
    for path in sorted(set(candidates)):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes() if path.is_file() else b"missing")
    digest.update(agent.encode())
    return digest.hexdigest()


def observe_adapter(root: Path, agent: str, component: str, session_id: str | None = None, detail: str | dict[str, str] = "", *, loaded_config_hash: str | None = None, loaded_bridge_version: str | None = None) -> None:
    if (agent not in VALID_AGENTS and not is_valid_agent_id(agent)) or not re.fullmatch(r"[a-z0-9_-]{1,50}", component):
        raise ValueError("invalid adapter observation")
    conn = connect(root)
    try:
        fields = {key: _sanitize_str(value, 100) for key, value in detail.items() if key in {"client_name", "protocol_client_version", "operation"}} if isinstance(detail, dict) else {"detail": _sanitize_str(detail, 300)}
        receipt_detail = json.dumps({"client_version": client_runtime_version(agent), **fields}, ensure_ascii=False)
        conn.execute(
            "INSERT INTO adapter_observations (agent,component,session_id,observed_at,bridge_version,config_hash,git_head,detail) VALUES (?,?,?,?,?,?,?,?)",
            (agent, component, session_identity(agent, session_id), _iso(), loaded_bridge_version or bridge_version(), loaded_config_hash or adapter_config_hash(root, agent), git_head(root), receipt_detail),
        )
        conn.commit()
    finally:
        conn.close()


def _sanitize_str(v: Any, max_len: int = 500) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    s = SECRET_VALUE_RE.sub("[REDACTED]", s)
    s = SECRET_ASSIGNMENT_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", s)
    if len(s) > max_len:
        s = s[: max_len - 1] + "\u2026"
    return s


def _sanitize_list(v: Any, max_items: int = 40) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        parts = [p.strip() for p in v.split(",") if p.strip()]
    elif isinstance(v, (list, tuple)):
        parts = [str(p).strip() for p in v if str(p).strip()]
    else:
        parts = [str(v)]
    out = []
    for p in parts[:max_items]:
        if SECRET_VALUE_RE.search(p) or (SECRET_KEY_RE.search(p) and len(p) > 40):
            continue
        out.append(_sanitize_str(p, 300))
    return out


def _text_bytes(value: str) -> int:
    return len(value.encode("utf-8"))


def _validate_agent(agent: Any, field: str = "agent") -> str | None:
    value = str(agent or "").strip().lower()
    if not is_handoff_agent(value):
        return (
            f"{field} must be a known agent ({', '.join(sorted(KNOWN_AGENTS))}) "
            "or a custom slug matching [a-z][a-z0-9_-]{0,29}"
        )
    return None


def _validate_handoff_scope(root: Path, scope: Any) -> tuple[list[str], str | None]:
    values = _sanitize_list(scope, max_items=51)
    if len(values) > 50:
        return [], "scope must contain at most 50 paths"
    out: list[str] = []
    for raw in values:
        path = safe_repo_path(root, raw)
        if not path:
            return [], f"invalid scope path: {raw}"
        if _is_secret_path(path):
            return [], f"secret-bearing scope path is not allowed: {raw}"
        # Ownership concerns physical files, including aliases through symlinks.
        path = (root / path).resolve().relative_to(root.resolve()).as_posix()
        if path == '.':
            return [], f"repository-root scope is not allowed: {raw}"
        if _is_secret_path(path):
            return [], f"secret-bearing scope path is not allowed: {raw}"
        out.append(path)
    return out, None


def _is_secret_path(path: str) -> bool:
    parts = {p.lower() for p in Path(path).parts}
    if any(p == ".env" or p.startswith(".env.") for p in parts):
        return True
    if any(p in parts for p in {"credentials", "secrets"}):
        return True
    return Path(path).suffix.lower() in {".pem", ".key", ".p12", ".pfx"}


def _validate_handoff_id(value: Any) -> str | None:
    handoff_id = str(value or "").strip()
    if not re.fullmatch(r"H-[0-9]{6,12}", handoff_id):
        return None
    return handoff_id


def _source_state(root: Path, source_head: str, source_branch: str) -> dict[str, Any]:
    current_head = git_head(root)
    changed = bool(source_head and source_head != "unknown" and source_head != current_head)
    result: dict[str, Any] = {
        "source_state_changed": changed,
        "current_head": current_head,
        "current_branch": git_branch(root),
    }
    if changed:
        result["warning"] = (
            "SOURCE STATE CHANGED: handoff was created at "
            f"{source_head[:12]}, current HEAD is {current_head[:12]}. "
            "Inspect the current Git state before proceeding."
        )
    return result


def safe_repo_path(root: Path, rel: str) -> str | None:
    if not rel or rel.strip() in {".", ".."}:
        return None
    rel = rel.strip().replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        return None
    if ".." in rel.split("/"):
        return None
    try:
        target = (root / rel).resolve()
        root_res = root.resolve()
        target.relative_to(root_res)
    except (ValueError, OSError):
        return None
    return str(Path(rel).as_posix())


def git_json(root: Path, *args: str, timeout: float = 5.0) -> str:
    try:
        out = subprocess.check_output(
            ["git", *args],
            cwd=str(root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
        )
        return out
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return ""


def git_head(root: Path) -> str:
    return git_json(root, "rev-parse", "HEAD").strip() or "unknown"


def git_branch(root: Path) -> str:
    b = git_json(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    return b or "unknown"


def working_tree_counts(root: Path) -> dict[str, int]:
    out = git_json(root, "status", "--porcelain")
    counts = {"modified": 0, "added": 0, "deleted": 0, "untracked": 0, "other": 0}
    for line in out.splitlines():
        if not line or len(line) < 2:
            continue
        x, y = line[0], line[1]
        if line.startswith("??"):
            counts["untracked"] += 1
        elif x == "A" or y == "A":
            counts["added"] += 1
        elif x == "D" or y == "D":
            counts["deleted"] += 1
        elif x in "M" or y in "M":
            counts["modified"] += 1
        else:
            counts["other"] += 1
    return counts


def _parse_json_field(raw: str | None) -> Any:
    if not raw:
        return []
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []


def project_status(root: Path, agent: str | None = None) -> dict[str, Any]:
    cfg = load_config(root)
    agent = detect_agent(agent)
    conn = connect(root)
    try:
        wt = working_tree_counts(root)
        claims = conn.execute(
            "SELECT agent, task, scope, created_at, expires_at FROM claims "
            "WHERE released=0 AND expires_at > ? ORDER BY created_at DESC LIMIT ?",
            (_iso(), int(cfg["status_max_claims"])),
        ).fetchall()
        own_tasks = conn.execute(
            "SELECT c.task,c.session_id,COALESCE(o.status,'active') AS status,o.next_action "
            "FROM claims c LEFT JOIN task_outcomes o ON o.claim_id=c.id "
            "WHERE c.agent=? AND c.released=0 AND c.expires_at>? ORDER BY c.id DESC LIMIT 3",
            (agent, _iso()),
        ).fetchall()
        changes = conn.execute(
            "SELECT agent, timestamp, summary, task, auto FROM changes "
            "ORDER BY id DESC LIMIT ?",
            (int(cfg["status_max_changes"]),),
        ).fetchall()
        decisions = conn.execute(
            "SELECT agent, timestamp, title FROM decisions ORDER BY id DESC LIMIT ?",
            (int(cfg["status_max_decisions"]),),
        ).fetchall()
        agents_seen = conn.execute(
            "SELECT agent, MAX(timestamp) AS last FROM changes GROUP BY agent ORDER BY last DESC"
        ).fetchall()
        attention = conn.execute(
            "SELECT o.task,o.agent,o.status,o.next_action FROM task_outcomes o JOIN claims c ON c.id=o.claim_id "
            "WHERE o.status='blocked' AND c.released=0 AND c.expires_at>? ORDER BY o.updated_at DESC LIMIT 3",
            (_iso(),),
        ).fetchall()
        abandoned = conn.execute(
            "SELECT task, agent FROM claims WHERE released=0 AND expires_at<=? ORDER BY expires_at DESC LIMIT 3", (_iso(),)
        ).fetchall()
        pending = []
        for c in changes:
            if c["summary"]:
                pending.append({"agent": c["agent"], "summary": c["summary"][:120]})
        handoffs = handoff_summary(root, agent)
        return {
            "project": cfg["project_name"],
            "project_id": cfg["project_id"],
            "root": str(root),
            "version": bridge_version(),
            "schema_version": db_schema_version(root),
            "branch": git_branch(root),
            "head": git_head(root)[:12],
            "working_tree": wt,
            "you_are": agent,
            "own_tasks": [{"task": r["task"], "session_id": r["session_id"], "status": r["status"], "next_action": r["next_action"] or ""} for r in own_tasks],
            "agents": [{"agent": r["agent"], "last": r["last"]} for r in agents_seen[:5]],
            "active_tasks": [
                {
                    "agent": r["agent"],
                    "task": r["task"],
                    "scope": _parse_json_field(r["scope"]),
                }
                for r in claims
            ],
            "recent_changes": [
                {
                    "agent": r["agent"],
                    "at": r["timestamp"],
                    "summary": r["summary"],
                    "task": r["task"],
                    "auto": bool(r["auto"]),
                }
                for r in changes
            ],
            "decisions": [
                {"agent": r["agent"], "at": r["timestamp"], "title": r["title"]}
                for r in decisions
            ],
            "pending": pending[:3],
            "task_attention": ([{"task": r["task"], "agent": r["agent"], "status": r["status"], "next_action": r["next_action"]} for r in attention] + [{"task": r["task"], "agent": r["agent"], "status": "abandoned"} for r in abandoned])[:3],
            "handoffs": handoffs,
        }
    finally:
        conn.close()


def recent_changes(
    root: Path,
    limit: int | None = None,
    since: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    cfg = load_config(root)
    lim = int(limit or cfg["recent_changes_default_limit"])
    lim = max(1, min(lim, int(cfg["recent_changes_max_limit"])))
    conn = connect(root)
    try:
        q = "SELECT * FROM changes"
        clauses: list[str] = []
        params: list[Any] = []
        if since:
            clauses.append("timestamp >= ?")
            params.append(since)
        if path:
            safe = safe_repo_path(root, path)
            if safe is None:
                return {"error": f"invalid path: {path}", "changes": []}
            clauses.append("files LIKE ?")
            params.append(f'%"{safe}"%')
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY id DESC LIMIT ?"
        params.append(lim)
        rows = conn.execute(q, params).fetchall()
        return {
            "count": len(rows),
            "changes": [
                {
                    "agent": r["agent"],
                    "at": r["timestamp"],
                    "task": r["task"],
                    "summary": r["summary"],
                    "files": _parse_json_field(r["files"]),
                    "tests": _parse_json_field(r["tests"]),
                    "decisions": _parse_json_field(r["decisions"]),
                    "issues": _parse_json_field(r["issues"]),
                    "next_action": r["next_action"],
                    "git_head": r["git_head"],
                    "branch": r["branch"],
                    "auto": bool(r["auto"]),
                    "event_id": r["event_id"],
                    "session_id": r["session_id"] or f"legacy:{r['agent']}",
                    "project_id": r["project_id"] or cfg["project_id"],
                    "worktree": r["worktree"],
                    "revision": r["revision"] or r["git_head"],
                    "schema_version": SCHEMA_VERSION,
                }
                for r in rows
            ],
        }
    finally:
        conn.close()


def record_change(
    root: Path,
    agent: str | None = None,
    task: str = "",
    summary: str = "",
    files: Any = None,
    tests: Any = None,
    decisions: Any = None,
    issues: Any = None,
    next_action: str = "",
    auto: bool = False,
    event_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    agent = detect_agent(agent)
    auto_revision = revision_fingerprint(root) if auto else None
    file_list = _sanitize_list(files)
    if auto and not file_list:
        out = git_json(root, "status", "--short", "--untracked-files=normal")
        file_list = [ln[3:].strip() for ln in out.splitlines() if len(ln) > 3]
        file_list = [f for f in file_list if f and not f.startswith(".agents/state/")][:40]
        if not file_list:
            return {"ok": True, "recorded": False, "reason": "no source changes"}
    if auto and not summary:
        summary = "auto git snapshot"
    summary = _sanitize_str(summary, 400)
    if not summary and not file_list:
        return {"ok": False, "error": "empty change (no summary or files)"}
    valid_files = [p for f in file_list if (p := safe_repo_path(root, f)) and not _is_secret_path(p) and not p.startswith(".agents/state/")]
    if not valid_files and not summary:
        return {"ok": False, "error": "no valid source files"}
    project_id = str(load_config(root)["project_id"])
    event = _sanitize_str(event_id, 200) if event_id else str(uuid.uuid4())
    if auto:
        event = "auto:" + str(auto_revision)
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        if event:
            prior = conn.execute("SELECT id FROM changes WHERE project_id=? AND event_id=?", (project_id, event)).fetchone()
            if prior:
                conn.rollback()
                return {"ok": True, "recorded": False, "duplicate": True, "id": prior[0], "agent": agent}
        cur = conn.execute(
            """
            INSERT INTO changes
            (agent, timestamp, task, summary, files, tests, decisions, issues,
             next_action, git_head, branch, auto, event_id, session_id, project_id, worktree, revision)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                agent,
                _iso(),
                _sanitize_str(task, 200),
                summary,
                json.dumps(valid_files),
                json.dumps(_sanitize_list(tests)),
                json.dumps(_sanitize_list(decisions)),
                json.dumps(_sanitize_list(issues)),
                _sanitize_str(next_action, 300),
                git_head(root),
                git_branch(root),
                1 if auto else 0,
                event,
                session_identity(agent, session_id),
                project_id,
                str(root.resolve()),
                git_head(root),
            ),
        )
        conn.commit()
        return {"ok": True, "recorded": True, "id": cur.lastrowid, "agent": agent, "event_id": event}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def claim_task(
    root: Path,
    task: str,
    scope: Any = None,
    agent: str | None = None,
    ttl_seconds: int | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    agent = detect_agent(agent)
    task = _sanitize_str(task, 200)
    if not task:
        return {"ok": False, "error": "task is required"}
    cfg = load_config(root)
    ttl = int(ttl_seconds or cfg["claim_ttl_seconds"])
    ttl = max(60, min(ttl, 86400))
    safe_scope, scope_error = _validate_handoff_scope(root, scope)
    if scope_error:
        return {"ok": False, "error": scope_error}
    session = session_identity(agent, session_id)
    if session.startswith("legacy:"):
        return {"ok": False, "error": "stable session_id is required to claim work"}
    now = time.time()
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conflicts = []
        rows = conn.execute(
            "SELECT id, agent, session_id, task, scope, expires_at FROM claims WHERE released=0 AND expires_at > ?",
            (_iso(now),),
        ).fetchall()
        own = None
        for r in rows:
            if r["agent"] == agent and (r["session_id"] or f"legacy:{agent}") == session and r["task"] == task:
                own = r
                continue
            other_scope = _parse_json_field(r["scope"])
            # Normalize historical lexical claims too; no database rewrite needed.
            other_scope = list(dict.fromkeys(other_scope + [
                (root / p).resolve().relative_to(root.resolve()).as_posix()
                for p in other_scope if safe_repo_path(root, p)
            ]))
            overlap = False
            if r["task"] == task:
                overlap = True
            for a in safe_scope:
                for b in other_scope:
                    if b == "." or a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                        overlap = True
                        break
                if overlap:
                    break
            if overlap:
                conflicts.append(
                    {"agent": r["agent"], "session_id": r["session_id"] or f"legacy:{r['agent']}", "task": r["task"], "scope": other_scope, "expires_at": r["expires_at"]}
                )
        if conflicts:
            conn.rollback()
            return {"ok": False, "conflict": True, "error": "task or scope is already claimed", "conflicts": conflicts}
        expires = _iso(now + ttl)
        if own:
            conn.execute("UPDATE claims SET expires_at=?, scope=? WHERE id=?", (expires, json.dumps(safe_scope or _parse_json_field(own["scope"])), own["id"]))
            claim_id = own["id"]
        else:
            cur = conn.execute(
                "INSERT INTO claims (agent, task, scope, created_at, expires_at, released, session_id, project_id, branch, worktree, base_revision) "
                "VALUES (?,?,?,?,?,0,?,?,?,?,?)",
                (agent, task, json.dumps(safe_scope), _iso(now), expires, session, str(cfg["project_id"]), git_branch(root), str(root.resolve()), git_head(root)),
            )
            claim_id = cur.lastrowid
        conn.commit()
        result: dict[str, Any] = {
            "ok": True,
            "agent": agent,
            "task": task,
            "scope": safe_scope,
            "expires_at": expires,
            "claim_id": claim_id,
            "session_id": session,
            "renewed": bool(own),
            "conflict": False,
        }
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def release_task(root: Path, task: str, agent: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    agent = detect_agent(agent)
    task = _sanitize_str(task, 200)
    session = session_identity(agent, session_id)
    if session.startswith("legacy:"):
        return {"ok": False, "released": 0, "error": "stable session_id is required to release work"}
    conn = connect(root)
    try:
        cur = conn.execute(
            "UPDATE claims SET released=1 WHERE agent=? AND task=? AND released=0 AND COALESCE(session_id,?)=?",
            (agent, task, f"legacy:{agent}", session_identity(agent, session_id)),
        )
        conn.commit()
        return {"ok": True, "released": cur.rowcount, "agent": agent, "task": task}
    finally:
        conn.close()


def active_tasks(root: Path) -> dict[str, Any]:
    conn = connect(root)
    try:
        rows = conn.execute(
            "SELECT agent, session_id, task, scope, created_at, expires_at, branch, worktree, base_revision FROM claims "
            "WHERE released=0 AND expires_at > ? ORDER BY created_at DESC LIMIT 20",
            (_iso(),),
        ).fetchall()
        return {
            "tasks": [
                {
                    "agent": r["agent"],
                    "session_id": r["session_id"] or f"legacy:{r['agent']}",
                    "task": r["task"],
                    "scope": _parse_json_field(r["scope"]),
                    "created_at": r["created_at"],
                    "expires_at": r["expires_at"],
                    "branch": r["branch"], "worktree": r["worktree"], "base_revision": r["base_revision"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


def update_task(
    root: Path, task: str, status: str, agent: str | None = None,
    session_id: str | None = None, summary: str = "", tests: Any = None,
    issues: Any = None, next_action: str = "",
) -> dict[str, Any]:
    """Record the owner's outcome; verification is separate from declaration."""
    agent = detect_agent(agent)
    session = session_identity(agent, session_id)
    if session.startswith("legacy:"):
        return {"ok": False, "error": "stable session_id is required to update work"}
    task = _sanitize_str(task, 200)
    if status not in {"active", "blocked", "declared_completed", "verified"}:
        return {"ok": False, "error": "invalid task status"}
    test_list = _sanitize_list(tests)
    if status == "verified" and not test_list:
        return {"ok": False, "error": "verification requires test evidence"}
    try:
        revision = revision_fingerprint(root)
    except RuntimeError:
        if status == "verified":
            return {"ok": False, "error": "cannot verify task: Git revision unavailable"}
        revision = "unknown"
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        claim = conn.execute(
            "SELECT id,agent,session_id,released,expires_at FROM claims WHERE task=? ORDER BY id DESC LIMIT 1",
            (task,),
        ).fetchone()
        if not claim or claim["agent"] != agent or (claim["session_id"] or f"legacy:{agent}") != session:
            conn.rollback()
            return {"ok": False, "conflict": True, "error": "task is not owned by this session"}
        previous = conn.execute("SELECT status FROM task_outcomes WHERE task=? AND claim_id=?", (task, claim["id"])).fetchone()
        if claim["expires_at"] <= _iso() or (claim["released"] and not (status == "verified" and previous and previous["status"] == "declared_completed")):
            conn.rollback()
            return {"ok": False, "conflict": True, "error": "claim has expired or been released"}
        if previous and previous["status"] == "verified" and status == "declared_completed":
            conn.rollback()
            return {"ok": False, "error": "cannot downgrade verified task"}
        conn.execute(
            """INSERT INTO task_outcomes
               (task,claim_id,status,agent,session_id,summary,tests,issues,next_action,revision,verified_revision,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(task) DO UPDATE SET claim_id=excluded.claim_id,status=excluded.status,
               agent=excluded.agent,session_id=excluded.session_id,summary=excluded.summary,
               tests=excluded.tests,issues=excluded.issues,next_action=excluded.next_action,
               revision=excluded.revision,verified_revision=excluded.verified_revision,updated_at=excluded.updated_at""",
            (task, claim["id"], status, agent, session, _sanitize_str(summary, 500),
             json.dumps(test_list), json.dumps(_sanitize_list(issues)), _sanitize_str(next_action, 300),
             revision, revision if status == "verified" else None, _iso()),
        )
        if status in {"declared_completed", "verified"}:
            conn.execute("UPDATE claims SET released=1 WHERE id=?", (claim["id"],))
        conn.commit()
        return {"ok": True, "task": task, "status": status, "revision": revision, "tests": test_list}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_tasks(root: Path, limit: int = 20) -> dict[str, Any]:
    now = _iso()
    try:
        revision = revision_fingerprint(root)
    except RuntimeError:
        revision = None
    conn = connect(root)
    try:
        rows = conn.execute(
            """SELECT c.*, o.status AS outcome_status,o.summary,o.tests,o.issues,o.next_action,
                      o.verified_revision,o.updated_at AS outcome_updated
               FROM claims c LEFT JOIN task_outcomes o ON o.claim_id=c.id
               ORDER BY c.id DESC LIMIT ?""",
            (max(1, min(int(limit), 50)),),
        ).fetchall()
        tasks = []
        for row in rows:
            outcome = row["outcome_status"]
            expired = row["expires_at"] <= now and not row["released"]
            state = "abandoned" if expired else outcome or ("released" if row["released"] else "active")
            stale = bool(outcome == "verified" and revision is not None and row["verified_revision"] != revision)
            unverified = bool(outcome == "verified" and revision is None)
            tasks.append({
                "task": row["task"], "agent": row["agent"], "session_id": row["session_id"] or f"legacy:{row['agent']}",
                "status": "verification_unverified" if unverified else "verification_stale" if stale else state, "scope": _parse_json_field(row["scope"]),
                "branch": row["branch"], "worktree": row["worktree"], "base_revision": row["base_revision"],
                "expires_at": row["expires_at"], "summary": row["summary"] or "",
                "tests": _parse_json_field(row["tests"]), "issues": _parse_json_field(row["issues"]),
                "next_action": row["next_action"] or "", "verified_revision": row["verified_revision"],
            })
        return {"ok": True, "project_id": load_config(root)["project_id"], "tasks": tasks}
    finally:
        conn.close()


def record_decision(
    root: Path,
    title: str,
    detail: str = "",
    agent: str | None = None,
) -> dict[str, Any]:
    agent = detect_agent(agent)
    title = _sanitize_str(title, 200)
    if not title:
        return {"ok": False, "error": "title is required"}
    conn = connect(root)
    try:
        cur = conn.execute(
            "INSERT INTO decisions (agent, timestamp, title, detail, git_head, branch) "
            "VALUES (?,?,?,?,?,?)",
            (
                agent,
                _iso(),
                title,
                _sanitize_str(detail, 800),
                git_head(root),
                git_branch(root),
            ),
        )
        conn.commit()
        return {"ok": True, "id": cur.lastrowid, "agent": agent}
    finally:
        conn.close()


def get_decisions(root: Path, limit: int = 10) -> dict[str, Any]:
    lim = max(1, min(int(limit), 50))
    conn = connect(root)
    try:
        rows = conn.execute(
            "SELECT agent, timestamp, title, detail, git_head, branch FROM decisions "
            "ORDER BY id DESC LIMIT ?",
            (lim,),
        ).fetchall()
        return {
            "decisions": [
                {
                    "agent": r["agent"],
                    "at": r["timestamp"],
                    "title": r["title"],
                    "detail": r["detail"],
                    "git_head": r["git_head"],
                    "branch": r["branch"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


def _handoff_result(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    keys = set(row.keys())
    summary_key = "result_summary" if "result_summary" in keys else "summary"
    created_key = "result_created_at" if "result_created_at" in keys else "created_at"
    return {
        "completed_by": row["completed_by"],
        "summary": row[summary_key],
        "outcome": row["outcome"],
        "findings": _parse_json_field(row["findings"]),
        "tests": _parse_json_field(row["tests"]),
        "recommended_action": row["recommended_action"],
        "created_at": row[created_key],
    }


def _handoff_payload(root: Path, row: sqlite3.Row, result: sqlite3.Row | None = None) -> dict[str, Any]:
    payload = {
        "id": row["id"],
        "event_id": row["event_id"],
        "project_id": row["project_id"] or load_config(root)["project_id"],
        "session_id": row["session_id"] or f"legacy:{row['from_agent']}",
        "schema_version": SCHEMA_VERSION,
        "from_agent": row["from_agent"],
        "to_agent": row["to_agent"],
        "type": row["type"],
        "task": row["task"],
        "title": row["title"],
        "summary": row["summary"],
        "scope": _parse_json_field(row["scope"]),
        "priority": row["priority"],
        "source": {
            "branch": row["source_branch"],
            "head": row["source_head"],
            "base_commit": row["base_commit"],
        },
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "acknowledged_at": row["acknowledged_at"],
    }
    if result is not None:
        payload["result"] = _handoff_result(result)
    payload.update(_source_state(root, row["source_head"], row["source_branch"]))
    return payload


def _next_handoff_id(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT next_id FROM handoff_sequence LIMIT 1").fetchone()
    number = int(row[0]) if row else 1
    if row is None:
        conn.execute("INSERT INTO handoff_sequence (next_id) VALUES (?)", (number + 1,))
    else:
        conn.execute("UPDATE handoff_sequence SET next_id=?", (number + 1,))
    return f"H-{number:06d}"


def request_handoff(
    root: Path,
    to_agent: str,
    type: str,
    task: str,
    title: str,
    summary: str,
    scope: Any = None,
    priority: str = "normal",
    base_commit: str | None = None,
    from_agent: str | None = None,
    event_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    sender = detect_agent(from_agent)
    error = _validate_agent(sender, "from_agent")
    if error:
        return {"ok": False, "error": error}
    error = _validate_agent(to_agent, "to_agent")
    if error:
        return {"ok": False, "error": error}
    if sender == str(to_agent).strip().lower():
        return {"ok": False, "error": "from_agent and to_agent must differ"}
    handoff_type = str(type or "").strip().lower()
    if handoff_type not in HANDOFF_TYPES:
        return {"ok": False, "error": f"type must be one of: {', '.join(sorted(HANDOFF_TYPES))}"}
    priority_value = str(priority or "normal").strip().lower()
    if priority_value not in HANDOFF_PRIORITIES:
        return {"ok": False, "error": f"priority must be one of: {', '.join(sorted(HANDOFF_PRIORITIES))}"}

    raw_task, raw_title, raw_summary = str(task or "").strip(), str(title or "").strip(), str(summary or "").strip()
    if not raw_task or len(raw_task) > 200:
        return {"ok": False, "error": "task is required and must be <= 200 characters"}
    if not raw_title or len(raw_title) > 200:
        return {"ok": False, "error": "title is required and must be <= 200 characters"}
    if not raw_summary or _text_bytes(raw_summary) > 4096:
        return {"ok": False, "error": "summary is required and must be <= 4096 bytes"}
    safe_scope, scope_error = _validate_handoff_scope(root, scope)
    if scope_error:
        return {"ok": False, "error": scope_error}
    base = _sanitize_str(base_commit, 200) if base_commit else None
    now = _iso()
    project_id = str(load_config(root)["project_id"])
    event = _sanitize_str(event_id, 200) if event_id else str(uuid.uuid4())
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        if event:
            prior = conn.execute("SELECT id FROM handoffs WHERE project_id=? AND event_id=?", (project_id, event)).fetchone()
            if prior:
                conn.rollback()
                return {"ok": True, "duplicate": True, "handoff": get_handoffs(root, handoff_id=prior["id"], agent=sender)["handoffs"][0]}
        handoff_id = _next_handoff_id(conn)
        conn.execute(
            """INSERT INTO handoffs
               (id, from_agent, to_agent, type, task, title, summary, scope, priority,
                source_branch, source_head, base_commit, status, created_at, updated_at, acknowledged_at,
                event_id, session_id, project_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?,?,?)""",
            (
                handoff_id, sender, str(to_agent).strip().lower(), handoff_type,
                _sanitize_str(raw_task, 200), _sanitize_str(raw_title, 200),
                _sanitize_str(raw_summary, 4096), json.dumps(safe_scope), priority_value,
                git_branch(root), git_head(root), base, "pending", now, now,
                event, session_identity(sender, session_id), project_id,
            ),
        )
        conn.commit()
        return {"ok": True, "handoff": get_handoffs(root, handoff_id=handoff_id, agent=sender)["handoffs"][0]}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_handoffs(
    root: Path,
    status: str | None = None,
    to_agent: str | None = None,
    from_agent: str | None = None,
    limit: int | None = None,
    handoff_id: str | None = None,
    agent: str | None = None,
) -> dict[str, Any]:
    current = detect_agent(agent)
    error = _validate_agent(current, "current_agent")
    if error:
        return {"ok": False, "error": error, "handoffs": []}
    for value, field in ((to_agent, "to_agent"), (from_agent, "from_agent")):
        if value is not None:
            error = _validate_agent(value, field)
            if error:
                return {"ok": False, "error": error, "handoffs": []}
    if status is not None and str(status).strip().lower() not in HANDOFF_STATUSES:
        return {"ok": False, "error": f"invalid status: {status}", "handoffs": []}
    parsed_id = _validate_handoff_id(handoff_id) if handoff_id else None
    if handoff_id and parsed_id is None:
        return {"ok": False, "error": "invalid handoff id", "handoffs": []}
    cfg = load_config(root)
    lim = int(limit or cfg.get("handoff_default_limit", 5))
    lim = max(1, min(lim, int(cfg.get("handoff_max_limit", 50))))
    to_value = str(to_agent).strip().lower() if to_agent else None
    from_value = str(from_agent).strip().lower() if from_agent else None
    if parsed_id is None and to_value is None and from_value is None:
        to_value = current
    clauses: list[str] = []
    params: list[Any] = []
    if parsed_id:
        clauses.append("h.id = ?")
        params.append(parsed_id)
    if status:
        clauses.append("h.status = ?")
        params.append(str(status).strip().lower())
    if to_value:
        clauses.append("h.to_agent = ?")
        params.append(to_value)
    if from_value:
        clauses.append("h.from_agent = ?")
        params.append(from_value)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Bandit B608 reviewed manually: where holds only literal fragments; values bound.
        rows = conn.execute(
            "SELECT h.*, r.completed_by, r.summary AS result_summary, r.outcome, "
            "r.findings, r.tests, r.recommended_action, r.created_at AS result_created_at "
            "FROM handoffs h LEFT JOIN handoff_results r ON r.handoff_id=h.id" +
            where + " ORDER BY h.created_at DESC LIMIT ?",  # nosec B608
            (*params, lim),
        ).fetchall()
        payloads: list[dict[str, Any]] = []
        for row in rows:
            result = row if row["completed_by"] is not None else None
            payloads.append(_handoff_payload(root, row, result))
        # Reading a completed result explicitly as its creator marks it seen.
        if from_value == current and status in {None, "completed"} and payloads:
            ids = [p["id"] for p in payloads if p["status"] == "completed" and p["from_agent"] == current and p["acknowledged_at"] is None]
            if ids:
                marks = ",".join("?" for _ in ids)
                conn.execute(
                    f"UPDATE handoffs SET acknowledged_at=?, updated_at=updated_at WHERE id IN ({marks})",  # nosec B608
                    (_iso(), *ids),
                )
                for payload in payloads:
                    if payload["id"] in ids:
                        payload["acknowledged_at"] = _iso()
        conn.commit()
        return {"ok": True, "count": len(payloads), "handoffs": payloads}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def accept_handoff(root: Path, handoff_id: str, agent: str | None = None) -> dict[str, Any]:
    current = detect_agent(agent)
    if _validate_agent(current, "current_agent"):
        return {"ok": False, "error": "current agent must be a known or custom agent slug"}
    parsed_id = _validate_handoff_id(handoff_id)
    if parsed_id is None:
        return {"ok": False, "error": "invalid handoff id"}
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        if row is None:
            conn.rollback()
            return {"ok": False, "error": "handoff not found", "conflict": False}
        if row["to_agent"] != current:
            conn.rollback()
            return {"ok": False, "error": "current agent is not the handoff recipient", "conflict": True}
        cur = conn.execute(
            "UPDATE handoffs SET status='accepted', updated_at=? WHERE id=? AND to_agent=? AND status='pending'",
            (_iso(), parsed_id, current),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return {"ok": False, "error": f"handoff cannot be accepted from status {row['status']}", "conflict": True}
        updated = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        conn.commit()
        return {"ok": True, "handoff": _handoff_payload(root, updated)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _validate_result(root: Path, summary: Any, outcome: Any, findings: Any, tests: Any, recommended_action: Any) -> tuple[dict[str, Any] | None, str | None]:
    raw_summary, raw_outcome, raw_action = str(summary or "").strip(), str(outcome or "").strip(), str(recommended_action or "").strip()
    if not raw_summary or _text_bytes(raw_summary) > 4096:
        return None, "result summary is required and must be <= 4096 bytes"
    if not raw_outcome or len(raw_outcome) > 200:
        return None, "outcome is required and must be <= 200 characters"
    if _text_bytes(raw_action) > 2048:
        return None, "recommended_action must be <= 2048 bytes"
    if findings is None:
        findings = []
    if not isinstance(findings, list) or len(findings) > 50:
        return None, "findings must be a list of at most 50 items"
    clean_findings: list[dict[str, Any]] = []
    for item in findings:
        if not isinstance(item, dict):
            return None, "each finding must be an object"
        severity = str(item.get("severity") or "").strip().lower()
        if severity not in HANDOFF_SEVERITIES:
            return None, f"finding severity must be one of: {', '.join(sorted(HANDOFF_SEVERITIES))}"
        file_path = safe_repo_path(root, str(item.get("file") or ""))
        if not file_path:
            return None, "finding file must be a safe repo-relative path"
        if _is_secret_path(file_path):
            return None, "finding file must not reference secret-bearing paths"
        if _text_bytes(str(item.get("summary") or "")) > 1000 or not str(item.get("summary") or "").strip():
            return None, "finding summary is required and must be <= 1000 bytes"
        finding: dict[str, Any] = {
            "severity": severity,
            "file": file_path,
            "summary": _sanitize_str(item.get("summary"), 1000),
        }
        if item.get("line") is not None:
            if isinstance(item.get("line"), bool) or not isinstance(item.get("line"), int) or item["line"] < 1:
                return None, "finding line must be a positive integer"
            finding["line"] = item["line"]
        clean_findings.append(finding)
    if tests is None:
        tests = []
    if not isinstance(tests, list) or len(tests) > 50:
        return None, "tests must be a list of at most 50 items"
    clean_tests = [_sanitize_str(value, 500) for value in tests]
    return {
        "summary": _sanitize_str(raw_summary, 4096),
        "outcome": _sanitize_str(raw_outcome, 200),
        "findings": clean_findings,
        "tests": clean_tests,
        "recommended_action": _sanitize_str(raw_action, 2048),
    }, None


def complete_handoff(
    root: Path,
    handoff_id: str,
    summary: str,
    outcome: str,
    findings: Any = None,
    tests: Any = None,
    recommended_action: str = "",
    agent: str | None = None,
) -> dict[str, Any]:
    current = detect_agent(agent)
    if _validate_agent(current, "current_agent"):
        return {"ok": False, "error": "current agent must be a known or custom agent slug"}
    parsed_id = _validate_handoff_id(handoff_id)
    if parsed_id is None:
        return {"ok": False, "error": "invalid handoff id"}
    clean, error = _validate_result(root, summary, outcome, findings, tests, recommended_action)
    if error:
        return {"ok": False, "error": error}
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        if row is None:
            conn.rollback()
            return {"ok": False, "error": "handoff not found", "conflict": False}
        if row["to_agent"] != current:
            conn.rollback()
            return {"ok": False, "error": "current agent is not the handoff recipient", "conflict": True}
        if row["status"] not in {"accepted", "in_progress"}:
            conn.rollback()
            return {"ok": False, "error": f"handoff cannot be completed from status {row['status']}", "conflict": True}
        now = _iso()
        conn.execute(
            "INSERT INTO handoff_results (handoff_id, completed_by, summary, outcome, findings, tests, recommended_action, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (parsed_id, current, clean["summary"], clean["outcome"], json.dumps(clean["findings"]), json.dumps(clean["tests"]), clean["recommended_action"], now),
        )
        conn.execute("UPDATE handoffs SET status='completed', updated_at=? WHERE id=? AND status IN ('accepted','in_progress')", (now, parsed_id))
        updated = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        result = conn.execute("SELECT * FROM handoff_results WHERE handoff_id=?", (parsed_id,)).fetchone()
        conn.commit()
        return {"ok": True, "handoff": _handoff_payload(root, updated, result)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancel_handoff(root: Path, handoff_id: str, reason: str = "", agent: str | None = None) -> dict[str, Any]:
    current = detect_agent(agent)
    if _validate_agent(current, "current_agent"):
        return {"ok": False, "error": "current agent must be a known or custom agent slug"}
    parsed_id = _validate_handoff_id(handoff_id)
    if parsed_id is None:
        return {"ok": False, "error": "invalid handoff id"}
    conn = connect(root)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        if row is None:
            conn.rollback()
            return {"ok": False, "error": "handoff not found", "conflict": False}
        if current not in {row["from_agent"], row["to_agent"]}:
            conn.rollback()
            return {"ok": False, "error": "current agent is not a handoff participant", "conflict": True}
        if row["status"] not in {"pending", "accepted", "in_progress"}:
            conn.rollback()
            return {"ok": False, "error": f"handoff cannot be cancelled from status {row['status']}", "conflict": True}
        conn.execute("UPDATE handoffs SET status='cancelled', updated_at=? WHERE id=? AND status IN ('pending','accepted','in_progress')", (_iso(), parsed_id))
        updated = conn.execute("SELECT * FROM handoffs WHERE id=?", (parsed_id,)).fetchone()
        conn.commit()
        return {"ok": True, "handoff": _handoff_payload(root, updated), "reason": _sanitize_str(reason, 500)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def handoff_summary(root: Path, agent: str | None = None) -> dict[str, Any]:
    current = detect_agent(agent)
    conn = connect(root)
    try:
        pending = conn.execute("SELECT to_agent, COUNT(*) AS count FROM handoffs WHERE status='pending' GROUP BY to_agent").fetchall()
        pending_by_agent = {row["to_agent"]: int(row["count"]) for row in pending}
        in_progress = int(conn.execute("SELECT COUNT(*) FROM handoffs WHERE status='in_progress'").fetchone()[0])
        unread = int(conn.execute("SELECT COUNT(*) FROM handoffs WHERE status='completed' AND from_agent=? AND acknowledged_at IS NULL", (current,)).fetchone()[0]) if is_handoff_agent(current) else 0
        next_row = conn.execute("SELECT * FROM handoffs WHERE status='pending' AND to_agent=? ORDER BY priority DESC, created_at ASC LIMIT 1", (current,)).fetchone() if is_handoff_agent(current) else None
        recent_results = conn.execute(
            "SELECT h.*, r.completed_by, r.summary AS result_summary, r.outcome, r.findings, r.tests, r.recommended_action, r.created_at AS result_created_at "
            "FROM handoffs h JOIN handoff_results r ON r.handoff_id=h.id WHERE h.from_agent=? AND h.status='completed' ORDER BY h.updated_at DESC LIMIT 2", (current,)
        ).fetchall() if is_handoff_agent(current) else []
        return {
            "pending_by_agent": {a: pending_by_agent.get(a, 0) for a in sorted(set(VALID_HANDOFF_AGENTS) | set(pending_by_agent))},
            "in_progress": in_progress,
            "completed_unread": unread,
            "next": {"id": next_row["id"], "from_agent": next_row["from_agent"], "to_agent": next_row["to_agent"], "type": next_row["type"], "task": next_row["task"]} if next_row else None,
            "recent_completed": [{"id": row["id"], "from_agent": row["from_agent"], "task": row["task"], "result": {"outcome": row["outcome"]}} for row in recent_results],
        }
    finally:
        conn.close()


def agent_registry(root: Path) -> dict[str, Any]:
    """Evidence-based view of known + observed agents and their states.

    States: blocked (blocked task outcome) > active (live claim) > busy
    (in-progress handoff) > seen (recorded change/observation) > available
    (known agent, no evidence yet) > unknown (custom slug never observed).
    """
    cfg = load_config(root)
    conn = connect(root)
    try:
        last_change = {r["agent"]: r["last"] for r in conn.execute(
            "SELECT agent, MAX(timestamp) AS last FROM changes GROUP BY agent")}
        claims = {r["agent"]: int(r["n"]) for r in conn.execute(
            "SELECT agent, COUNT(*) AS n FROM claims WHERE released=0 AND expires_at>? GROUP BY agent",
            (_iso(),))}
        pending = {r["to_agent"]: int(r["n"]) for r in conn.execute(
            "SELECT to_agent, COUNT(*) AS n FROM handoffs WHERE status='pending' GROUP BY to_agent")}
        in_progress = {r["to_agent"]: int(r["n"]) for r in conn.execute(
            "SELECT to_agent, COUNT(*) AS n FROM handoffs WHERE status='in_progress' GROUP BY to_agent")}
        blocked = {r["agent"]: int(r["n"]) for r in conn.execute(
            "SELECT agent, COUNT(*) AS n FROM task_outcomes WHERE status='blocked' GROUP BY agent")}
        observed = {r["agent"]: r["last"] for r in conn.execute(
            "SELECT agent, MAX(observed_at) AS last FROM adapter_observations GROUP BY agent")}
    finally:
        conn.close()
    ids = set(KNOWN_AGENTS) | set(last_change) | set(claims) | set(pending) | set(in_progress) | set(blocked) | set(observed)
    agents = []
    for agent_id in sorted(ids):
        if blocked.get(agent_id):
            state = "blocked"
        elif claims.get(agent_id):
            state = "active"
        elif in_progress.get(agent_id):
            state = "busy"
        elif agent_id in last_change or agent_id in observed:
            state = "seen"
        elif agent_id in KNOWN_AGENTS:
            state = "available"
        else:
            state = "unknown"
        agents.append({
            "agent": agent_id,
            "known": agent_id in KNOWN_AGENTS,
            "state": state,
            "last_change_at": last_change.get(agent_id),
            "last_observed_at": observed.get(agent_id),
            "active_claims": claims.get(agent_id, 0),
            "pending_handoffs": pending.get(agent_id, 0),
            "in_progress_handoffs": in_progress.get(agent_id, 0),
            "blocked_tasks": blocked.get(agent_id, 0),
            "binary": AGENT_BINARIES.get(agent_id),
        })
    return {"project_id": cfg["project_id"], "agents": agents}


def export_project(root: Path) -> dict[str, Any]:
    """Bounded JSON export of the coordination ledger (schema-versioned)."""
    cfg = load_config(root)
    # Direct read: get_handoffs() has seen-marking side effects for the sender.
    handoffs: list[dict[str, Any]] = []
    conn = connect(root)
    try:
        # Bandit B608 reviewed manually: where holds only literal fragments; values bound.
        rows = conn.execute(
            "SELECT h.*, r.completed_by, r.summary AS result_summary, r.outcome, "
            "r.findings, r.tests, r.recommended_action, r.created_at AS result_created_at "
            "FROM handoffs h LEFT JOIN handoff_results r ON r.handoff_id=h.id "
            "ORDER BY h.created_at DESC LIMIT 50"
        ).fetchall()
        for row in rows:
            handoffs.append(_handoff_payload(root, row, row if row["completed_by"] is not None else None))
    finally:
        conn.close()
    return {
        "export_format": "project-bridge-export/1",
        "bridge_version": bridge_version(),
        "schema_version": SCHEMA_VERSION,
        "exported_at": _iso(),
        "project_id": cfg["project_id"],
        "project_name": cfg["project_name"],
        "status": project_status(root),
        "recent_changes": recent_changes(root, limit=50),
        "decisions": get_decisions(root, limit=50),
        "tasks": get_tasks(root, limit=50),
        "handoffs": handoffs,
        "registry": agent_registry(root),
    }


BACKUP_FORMAT = "project-bridge-backup/1"
_BACKUP_DB_NAME = "project-bridge.sqlite"
_BACKUP_MANIFEST = "manifest.json"


def _snapshot_db(root: Path, dest: Path) -> None:
    """Consistent copy of the ledger via SQLite's backup API (includes WAL)."""
    src = connect(root)
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        # Explicit close: sqlite3's context manager does not close, and an
        # open destination blocks unlinking the snapshot on Windows.
        dst.close()
        src.close()
    _chmod_private(dest)


def create_backup(root: Path, out: Path) -> dict[str, Any]:
    """Restorable, transferable snapshot: SQLite ledger + manifest.

    Distinct from `bridge export` (informational, bounded, not restorable):
    a backup restores the full ledger on another clone of the same project
    (matched by project.id, independent of absolute paths). No sync daemon,
    no central database; transfer the file however you already move files.
    Stop Bridge clients before restoring; the backup file itself is
    owner-only on POSIX and may contain coordination summaries.
    """
    root = Path(root).resolve()
    project_id = load_config(root).get("project_id")
    if not project_id:
        raise ValueError("project identity missing; run bridge init first")
    out = Path(out)
    if out.exists():
        raise ValueError(f"backup already exists: {out}")
    state_dir = root / ".agents" / "state"
    _db_path(root)  # creates/validates the state directory
    fd, tmp_name = tempfile.mkstemp(prefix=".backup-snapshot-", suffix=".sqlite", dir=state_dir)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        _snapshot_db(root, tmp)
        manifest = {
            "format": BACKUP_FORMAT,
            "project_id": project_id,
            "bridge_version": bridge_version(),
            "schema_version": db_schema_version(root),
            "created_at": _iso(),
            "files": {_BACKUP_DB_NAME: hashlib.sha256(tmp.read_bytes()).hexdigest()},
        }
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh, zipfile.ZipFile(fh, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(_BACKUP_MANIFEST, json.dumps(manifest, indent=2) + "\n")
            zf.write(tmp, _BACKUP_DB_NAME)
        _chmod_private(out)
        return {"ok": True, "backup": str(out), "project_id": project_id,
                "schema_version": manifest["schema_version"], "bytes": out.stat().st_size}
    finally:
        if tmp.exists():
            tmp.unlink()


def restore_backup(root: Path, backup_path: Path, force: bool = False) -> dict[str, Any]:
    """Restore a `create_backup` snapshot into this project's state directory.

    Validates manifest, project identity and checksum, integrity-checks the
    staged database, and refuses to overwrite a non-empty ledger unless
    `force` is set. Stop Bridge clients first. Restoring the same backup
    twice (with --force) yields the same state: the operation is idempotent.
    Older schemas migrate through the normal connect() path afterwards.
    """
    root = Path(root).resolve()
    project_id = load_config(root).get("project_id")
    if not project_id:
        raise ValueError("project identity missing; run bridge init first")
    try:
        with zipfile.ZipFile(backup_path) as zf:
            if sorted(zf.namelist()) != sorted([_BACKUP_MANIFEST, _BACKUP_DB_NAME]):
                raise ValueError("backup contents do not match the expected format")
            manifest = json.loads(zf.read(_BACKUP_MANIFEST))
            data = zf.read(_BACKUP_DB_NAME)
    except (OSError, zipfile.BadZipFile, ValueError, KeyError) as exc:
        raise ValueError(f"not a readable {BACKUP_FORMAT} backup: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT:
        raise ValueError("backup manifest format is not recognized")
    if manifest.get("project_id") != project_id:
        raise ValueError("backup belongs to a different project (project_id mismatch)")
    expected = (manifest.get("files") or {}).get(_BACKUP_DB_NAME)
    if not expected or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("backup checksum mismatch; refusing to restore")
    db_path = _db_path(root)
    state_dir = db_path.parent
    fd, stage_name = tempfile.mkstemp(prefix=".restore-stage-", suffix=".sqlite", dir=state_dir)
    final_tmp: Path | None = None
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        _chmod_private(Path(stage_name))
        ro = sqlite3.connect(f"file:{stage_name}?mode=ro", uri=True)
        try:
            if ro.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("backup database failed integrity check")
            row = ro.execute("SELECT version FROM schema_version").fetchone()
            schema = int(row[0]) if row else 0
        finally:
            ro.close()
        if schema > SCHEMA_VERSION:
            raise ValueError(f"backup schema v{schema} is newer than supported v{SCHEMA_VERSION}")
        if db_path.exists() and not force:
            existing = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            try:
                tables = {r[0] for r in existing.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
                count_queries = {
                    "changes": "SELECT COUNT(*) FROM changes",
                    "claims": "SELECT COUNT(*) FROM claims",
                    "decisions": "SELECT COUNT(*) FROM decisions",
                    "handoffs": "SELECT COUNT(*) FROM handoffs",
                    "task_outcomes": "SELECT COUNT(*) FROM task_outcomes",
                }
                total = sum(existing.execute(query).fetchone()[0]
                            for table, query in count_queries.items() if table in tables)
            finally:
                existing.close()
            if total:
                raise ValueError("target state is not empty; stop Bridge clients and pass --force to overwrite")
        fd, final_name = tempfile.mkstemp(prefix=".restore-final-", suffix=".sqlite", dir=state_dir)
        os.close(fd)
        final_tmp = Path(final_name)
        src = sqlite3.connect(f"file:{stage_name}?mode=ro", uri=True)
        dst = sqlite3.connect(str(final_tmp))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        _chmod_private(final_tmp)
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = db_path.with_name(db_path.name + suffix)
            if sidecar.exists():
                sidecar.unlink()
        os.replace(final_tmp, db_path)
        final_tmp = None
        _chmod_private(db_path)
        return {"ok": True, "restored_from": str(backup_path), "project_id": project_id,
                "schema_version": schema}
    finally:
        for leftover in (Path(stage_name), final_tmp):
            if leftover is not None and leftover.exists():
                leftover.unlink()


def compact_status_text(root: Path) -> str:
    cfg = load_config(root)
    st = project_status(root)
    lines = [
        "PROJECT",
        str(st["project"]),
        f"ID {st['project_id']}",
        "",
        "ROOT",
        str(st["root"]),
        "",
        "PROJECT BRIDGE",
        f"{st['version']}  (schema {st['schema_version']})",
        "",
        "BRANCH",
        str(st["branch"]),
        f"HEAD {st['head']}",
        f"You are: {st['you_are']}",
        "",
        "Working tree:",
    ]
    wt = st["working_tree"]
    lines.append(
        f"  {wt['modified']} modified, {wt['added']} added, "
        f"{wt['deleted']} deleted, {wt['untracked']} untracked"
    )
    if st.get("own_tasks"):
        lines += ["", "Your agent's claims:"]
        for t in st["own_tasks"]:
            lines.append(f"- {t['task']} ({t['status']}, session {t['session_id']})")
            if t['next_action']:
                lines.append(f"  Next: {t['next_action'][:120]}")
    if st["active_tasks"]:
        lines += ["", "Active claims:"]
        for t in st["active_tasks"][:3]:
            lines.append(f"- {t['agent']} \u2192 {t['task']}")
    if st.get("task_attention"):
        lines += ["", "Task attention:"]
        for item in st["task_attention"]:
            lines.append(f"- {item['agent']}: {item['task']} ({item['status']})")
            if item.get('next_action'):
                lines.append(f"  Next: {item['next_action'][:120]}")
    if st["recent_changes"]:
        lines += ["", "Recent changes:"]
        for c in st["recent_changes"][:3]:
            flag = " (auto)" if c["auto"] else ""
            sm = (c["summary"] or "")[:80]
            lines.append(f"- {c['agent']}: {sm}{flag}")
    if st["decisions"]:
        lines += ["", "Recent decisions:"]
        for d in st["decisions"][:2]:
            lines.append(f"- {d['title']}")
    hs = st.get("handoffs") or {}
    lines += ["", "HANDOFFS"]
    pending_for_you = int((hs.get("pending_by_agent") or {}).get(st["you_are"], 0))
    lines.append(f"Pending for {st['you_are'].capitalize():<8} {pending_for_you}")
    for name in ("codex", "opencode", "agy"):
        if name != st["you_are"]:
            lines.append(f"Pending for {name.capitalize():<8} {int((hs.get('pending_by_agent') or {}).get(name, 0))}")
    for name in sorted(set(KNOWN_AGENTS) - {"codex", "opencode", "agy"}):
        if name != st["you_are"] and int((hs.get("pending_by_agent") or {}).get(name, 0)) > 0:
            lines.append(f"Pending for {name.capitalize():<8} {int((hs.get('pending_by_agent') or {}).get(name, 0))}")
    lines.append(f"In progress             {int(hs.get('in_progress') or 0)}")
    lines.append(f"Completed unread        {int(hs.get('completed_unread') or 0)}")
    next_handoff = hs.get("next")
    if next_handoff:
        lines += ["", "NEXT", next_handoff["id"], f"{next_handoff['from_agent']} → {next_handoff['to_agent']}", next_handoff["type"], next_handoff["task"]]
    completed = hs.get("recent_completed") or []
    if completed:
        lines += ["", "Completed results for you:"]
        for item in completed[:2]:
            result = item.get("result") or {}
            lines.append(f"- {item['id']} {item['from_agent']} completed {item['task']}")
            lines.append(f"  {result.get('outcome', 'completed')}")
    lines += [
        "",
        "Git is authoritative for code. Bridge is coordination only.",
        "Before substantial edits: check active_tasks / claim_task.",
    ]
    text = "\n".join(lines)
    limit = int(cfg.get("status_max_bytes") or 2048)
    encoded = text.encode('utf-8')
    return text if len(encoded) <= limit else encoded[:max(0, limit - 3)].decode('utf-8', errors='ignore') + "\u2026"


def _cli(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - stream may be replaced by embedders
        pass
    root = repo_root()
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "call":
        raw = sys.stdin.read(65537)
        if len(raw) > 65536:
            print(json.dumps({"ok": False, "error": "call payload exceeds 64 KiB"}))
            return 2
        try:
            request = json.loads(raw)
            if len(argv) > 2:
                request = {"name": argv[2], "arguments": request}
            if not isinstance(request, dict) or not isinstance(request.get("arguments", {}), dict):
                raise ValueError("call requires an object with arguments object")
            try:
                from . import server  # package mode
            except ImportError:
                import server  # kit-copy mode (flat files)
            server.ROOT = root
            result = server.call_tool(str(request.get("name") or ""), request.get("arguments") or {})
            payload = result["content"][0]["text"]
            try:
                print(json.dumps(json.loads(payload), ensure_ascii=False))
            except ValueError:
                print(json.dumps({"ok": False, "error": payload}, ensure_ascii=False))
            return 1 if result["isError"] else 0
        except (ValueError, TypeError):
            print(json.dumps({"ok": False, "error": "invalid call JSON"}))
            return 2
    elif cmd == "status":
        print(compact_status_text(root))
    elif cmd == "auto-record":
        print(json.dumps(record_change(root, auto=True)))
    elif cmd == "json-status":
        print(json.dumps(project_status(root), indent=2))
    elif cmd == "version":
        print(f"Project Bridge {bridge_version()} (schema {db_schema_version(root)})")
    elif cmd == "handoffs":
        hs = handoff_summary(root)
        print("HANDOFFS")
        for name in sorted(set(KNOWN_AGENTS) | set(hs.get("pending_by_agent") or {})):
            print(f"Pending for {name.capitalize():<8} {int((hs['pending_by_agent'] or {}).get(name, 0))}")
        print(f"In progress             {int(hs.get('in_progress') or 0)}")
        print(f"Completed unread        {int(hs.get('completed_unread') or 0)}")
        if hs.get("next"):
            nxt = hs["next"]
            print("\nNEXT")
            print(nxt["id"])
            print(f"{nxt['from_agent']} → {nxt['to_agent']}")
            print(nxt["type"])
            print(nxt["task"])
    elif cmd == "handoff":
        if len(argv) < 3:
            print("handoff id is required", file=sys.stderr)
            return 2
        print(json.dumps(get_handoffs(root, handoff_id=argv[2], agent=detect_agent()), indent=2))
    elif cmd == "agy-project-name":
        print(agy_project_name(root))
    elif cmd == "agy-ensure-binding":
        name = argv[2] if len(argv) > 2 else None
        print(json.dumps(ensure_agy_binding(root, name)))
    elif cmd == "agy-stop":
        # AGY Stop hook contract: the response must unmarshal into AGY's
        # StopHookResult proto. bridge's own {"ok": ...} payload is rejected
        # (unknown field "ok"), so record first, then emit an empty object
        # which means "do not block termination".
        record_change(root, auto=True)
        print("{}")
    elif cmd == "agy-preinvocation":
        # AGY PreInvocation hook contract: hook context arrives as JSON on
        # stdin, and the handler must emit {"injectSteps": [...]} on stdout
        # for the text to be injected into the model context.
        if not sys.stdin.isatty():
            try:
                sys.stdin.read()
            except Exception:
                pass
        print(
            json.dumps(
                {"injectSteps": [{"ephemeralMessage": compact_status_text(root)}]}
            )
        )
    else:
        print(f"unknown cmd: {cmd}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))
