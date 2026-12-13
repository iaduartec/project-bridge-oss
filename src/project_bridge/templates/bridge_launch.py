#!/usr/bin/env python3
"""Project Bridge launcher for package-mode Codex hooks (stdlib only).

Installed by `bridge init` at .agents/scripts/bridge-launch.py. Codex runs
hook commands with the session cwd anywhere in the repo, so hooks invoke
this script by git-root path. It resolves the Bridge installation recorded
by init in the gitignored .agents/config/local.json (same contract as the
OpenCode integration) and execs it, so hooks keep working when Codex's PATH
differs from the terminal's and the system python3 cannot import
project_bridge (uv/pipx-isolated installs). Fallbacks, in order: the
`bridge` executable on PATH, then this interpreter with
`-m project_bridge.cli`. The pseudo-subcommand `adapter` dispatches to
`project_bridge.adapter` (lifecycle receipts) instead of the CLI.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _root() -> Path:
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / ".agents" / "config" / "bridge.json").is_file() or (
                candidate / ".agents" / "config" / "local.json").is_file():
            return candidate
    return here.parents[2] if len(here.parents) > 2 else Path.cwd()


def _exec(argv: list[str], env: dict[str, str]) -> None:
    try:
        if os.name == "nt":
            # os.execve is unreliable on Windows for this relaunch (it can
            # fault the interpreter); a subprocess with inherited stdio
            # preserves the hook contract exactly.
            sys.exit(subprocess.call(argv, env=env))
        os.execve(argv[0], argv, env)
    except OSError as exc:
        print(f"project-bridge launcher failed ({type(exc).__name__}); run bridge doctor", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    argv = sys.argv[1:]
    root = _root()
    cfg: dict = {}
    try:
        data = json.loads((root / ".agents" / "config" / "local.json").read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg = data
    except (OSError, ValueError):
        pass
    env = dict(os.environ)
    python = str(cfg.get("python_executable") or "")
    pythonpath = str(cfg.get("pythonpath") or "")
    if python and Path(python).is_absolute() and Path(python).is_file():
        if pythonpath:
            existing = env.get("PYTHONPATH")
            env["PYTHONPATH"] = f"{pythonpath}{os.pathsep}{existing}" if existing else pythonpath
        if argv and argv[0] == "adapter":
            _exec([python, "-m", "project_bridge.adapter", *argv[1:]], env)
        _exec([python, "-m", "project_bridge.cli", *argv], env)
    bridge = shutil.which("bridge")
    if bridge:
        _exec([bridge, *argv], env)
    if argv and argv[0] == "adapter":
        _exec([sys.executable, "-m", "project_bridge.adapter", *argv[1:]], env)
    _exec([sys.executable, "-m", "project_bridge.cli", *argv], env)


if __name__ == "__main__":
    main()
