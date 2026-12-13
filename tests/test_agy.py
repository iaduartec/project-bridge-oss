#!/usr/bin/env python3
"""Focused AGY CLI integration checks; run with python3 .agents/project-bridge/test_agy.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from project_bridge import installer  # noqa: E402

ROOT: Path  # staged below (kit-installed workspace named mission-bridge)


def _stage_workspace(base: Path) -> Path:
    global ROOT
    ROOT = base / "mission-bridge"
    ROOT.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(ROOT)], check=True)
    result = installer.init_project(ROOT, agents=["agy"], kit=True)
    assert result["ok"], result
    return ROOT


def main() -> int:
    if sys.platform == "win32":
        # The kit AGY launcher is a POSIX bash script; native Windows uses
        # package-mode configs. Skipping here is honest, not a pass claim.
        print("SKIP: test_agy (POSIX bash launcher) on Windows")
        return 0
    with tempfile.TemporaryDirectory(prefix="project-bridge-agy-stage-") as stage:
        return _run(list(stage_parents(stage)))


def stage_parents(stage: str):
    yield stage


def _run(_stage: list) -> int:
    _stage_workspace(Path(_stage[0]))
    with tempfile.TemporaryDirectory(prefix="project-bridge-agy-test-") as tmp:
        tmp_path = Path(tmp)
        fake_bin = tmp_path / "bin"
        fake_bin.mkdir()
        capture = tmp_path / "args.json"
        fake_agy = fake_bin / "agy"
        fake_agy.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "with open(os.environ['AGY_CAPTURE'], 'w') as f: "
            "json.dump({'args': sys.argv[1:], 'cwd': os.getcwd(), 'pwd': os.environ.get('PWD')}, f)\n",
            encoding="utf-8",
        )
        fake_agy.chmod(0o755)
        legacy_dir = tmp_path / "legacy-project-records"
        env = {
            **os.environ,
            "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "AGY_CAPTURE": str(capture),
            "AGY_PROJECTS_DIR": str(legacy_dir),
        }
        subprocess.run(
            [str(ROOT / ".agents/scripts/agy-project"), "--no-bind", "--print", "/hooks"],
            cwd=tmp_path,
            env=env,
            check=True,
        )
        received = json.loads(capture.read_text(encoding="utf-8"))
        args = received['args']
        assert args == ["--project", "mission-bridge", "--print", "/hooks"], args
        assert Path(received['cwd']).resolve() == ROOT.resolve(), received
        assert Path(received['pwd']).resolve() == ROOT.resolve(), received
        assert not legacy_dir.exists(), "launcher wrote a legacy global binding"
        subprocess.run(
            [str(ROOT / '.agents/scripts/agy-project'), '--print', '/hooks'],
            cwd=tmp_path,
            env={**env, 'PROJECT_BRIDGE_ROOT': os.path.relpath(ROOT, tmp_path)},
            check=True,
        )
        relative = json.loads(capture.read_text(encoding='utf-8'))
        assert Path(relative['cwd']).resolve() == ROOT.resolve() and Path(relative['pwd']).resolve() == ROOT.resolve(), relative

    workspace_mcp = json.loads((ROOT / ".agents/mcp_config.json").read_text(encoding="utf-8"))
    assert "project-bridge" in workspace_mcp["mcpServers"]
    plugin = json.loads(
        (ROOT / ".agents/plugins/project-bridge/plugin.json").read_text(encoding="utf-8")
    )
    assert plugin["name"] == "project-bridge"

    print("PASS: launcher selects configured AGY project and preserves arguments")
    print("PASS: launcher does not create legacy global binding records")
    print("PASS: workspace MCP and plugin manifest parse")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
