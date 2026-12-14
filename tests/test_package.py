#!/usr/bin/env python3
"""OSS-package tests: agent registry, schema v4, installer round-trip, export.

Run: python3 -m unittest tests.test_package  (package installed or src on path)
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from project_bridge import bridge, installer  # noqa: E402


def _git_repo() -> Path:
    td = Path(tempfile.mkdtemp(prefix="pb-pkg-"))
    subprocess.check_call(["git", "init", "-q"], cwd=td)
    subprocess.check_call(["git", "config", "user.email", "t@example.com"], cwd=td)
    subprocess.check_call(["git", "config", "user.name", "T"], cwd=td)
    (td / "README.md").write_text("x\n")
    subprocess.check_call(["git", "add", "README.md"], cwd=td)
    subprocess.check_call(["git", "commit", "-q", "-m", "init"], cwd=td)
    return td


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.root = _git_repo()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_registry_states_are_evidence_based(self):
        registry = {a["agent"]: a for a in bridge.agent_registry(self.root)["agents"]}
        self.assertEqual(registry["codex"]["state"], "available")
        self.assertTrue(registry["claude-code"]["known"])
        bridge.claim_task(self.root, "t1", agent="codex", session_id="s1")
        bridge.record_change(self.root, agent="agy", summary="did thing")
        registry = {a["agent"]: a for a in bridge.agent_registry(self.root)["agents"]}
        self.assertEqual(registry["codex"]["state"], "active")
        self.assertEqual(registry["agy"]["state"], "seen")

    def test_custom_agent_slug_handoff_and_unknown_rejected(self):
        created = bridge.request_handoff(
            self.root, "my-agent", "implement", "x", "X", "please",
            from_agent="codex")
        self.assertTrue(created["ok"], created)
        accepted = bridge.accept_handoff(
            self.root, created["handoff"]["id"], agent="my-agent")
        self.assertTrue(accepted["ok"], accepted)
        bad = bridge.request_handoff(
            self.root, "unknown", "implement", "x", "X", "please",
            from_agent="codex")
        self.assertFalse(bad["ok"])

    def test_export_is_bounded_and_versioned(self):
        bridge.record_change(self.root, agent="codex", summary="work")
        data = bridge.export_project(self.root)
        self.assertEqual(data["export_format"], "project-bridge-export/1")
        self.assertEqual(data["schema_version"], bridge.SCHEMA_VERSION)
        json.dumps(data)  # serialisable


class EntryPointAliasTest(unittest.TestCase):
    def test_project_bridge_alias_runs_when_installed(self):
        # Collision-free entry point (stock Linux `bridge` is iproute2).
        # Only meaningful where the package is installed (CI editable);
        # skips in bare source-tree runs.
        exe = shutil.which("project-bridge")
        if not exe:
            self.skipTest("project-bridge entry point not installed in this environment")
        result = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Project Bridge", result.stdout)


class LedgerPermissionsTest(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'POSIX mode bits do not apply on Windows')
    def test_sqlite_ledger_is_owner_only_on_posix(self):
        root = _git_repo()
        self.addCleanup(shutil.rmtree, root, True)
        conn = bridge.connect(root)
        conn.close()
        mode = stat.S_IMODE((root / '.agents/state/project-bridge.sqlite').stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertEqual(stat.S_IMODE((root / '.agents/state').stat().st_mode), 0o700)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX mode bits do not apply on Windows')
    def test_preexisting_loose_ledger_and_sidecars_are_tightened(self):
        root = _git_repo()
        self.addCleanup(shutil.rmtree, root, True)
        conn = bridge.connect(root)
        bridge.record_change(root, agent='codex', summary='synthetic')
        conn.close()
        db = root / '.agents/state/project-bridge.sqlite'
        db.chmod(0o644)
        (root / '.agents/state').chmod(0o755)  # loose but still traversable
        wal = db.with_name(db.name + '-wal')
        if wal.exists():
            wal.chmod(0o644)
        conn = bridge.connect(root)
        conn.close()
        self.assertEqual(stat.S_IMODE(db.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((root / '.agents/state').stat().st_mode), 0o700)
        if wal.exists():
            self.assertEqual(stat.S_IMODE(wal.stat().st_mode), 0o600)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX mode bits do not apply on Windows')
    def test_newer_schema_db_is_tightened_even_when_refused(self):
        root = _git_repo()
        self.addCleanup(shutil.rmtree, root, True)
        conn = bridge.connect(root)
        conn.execute('UPDATE schema_version SET version=?', (bridge.SCHEMA_VERSION + 1,))
        conn.commit()
        conn.close()
        db = root / '.agents/state/project-bridge.sqlite'
        db.chmod(0o644)
        with self.assertRaises(RuntimeError):
            bridge.connect(root)
        self.assertEqual(stat.S_IMODE(db.stat().st_mode), 0o600)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX mode bits do not apply on Windows')
    def test_migration_backup_and_export_are_owner_only(self):
        root = _git_repo()
        self.addCleanup(shutil.rmtree, root, True)
        conn = bridge.connect(root)
        conn.execute('UPDATE schema_version SET version=3')
        conn.commit()
        conn.close()
        conn = bridge.connect(root)  # triggers the pre-v4 backup snapshot
        conn.close()
        backup = root / '.agents/state/project-bridge.sqlite.pre-v4.bak'
        self.assertTrue(backup.is_file(), list((root / '.agents/state').iterdir()))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        out = root / 'export.json'
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / 'src'))
        result = subprocess.run([sys.executable, '-m', 'project_bridge.cli', 'export', '--out', str(out)],
                                cwd=root, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)


class BackupRestoreTest(unittest.TestCase):
    def setUp(self):
        self.root = _git_repo()
        self.addCleanup(shutil.rmtree, self.root, True)
        result = installer.init_project(self.root, agents=['codex', 'opencode'])
        assert result['ok'], result
        bridge.claim_task(self.root, 'transfer-task', agent='codex', session_id='s1')
        bridge.record_decision(self.root, 'Keep stdlib-only', agent='codex')
        bridge.request_handoff(self.root, 'opencode', 'review', 'transfer-task', 'Review',
                               'check transfer', from_agent='codex', session_id='s1')
        self.backup = self.root.parent / (self.root.name + '-backup.zip')

    def _wipe_state(self):
        state = self.root / '.agents/state'
        for path in state.iterdir():
            if path.name != '.gitkeep':
                path.unlink()

    def test_round_trip_restores_coordination_state(self):
        created = bridge.create_backup(self.root, self.backup)
        self.assertTrue(created['ok'], created)
        self._wipe_state()
        self.assertEqual(bridge.get_tasks(self.root)['tasks'], [])
        restored = bridge.restore_backup(self.root, self.backup)
        self.assertTrue(restored['ok'], restored)
        tasks = bridge.get_tasks(self.root)['tasks']
        self.assertEqual([t['task'] for t in tasks], ['transfer-task'])
        handoffs = bridge.export_project(self.root)['handoffs']
        self.assertEqual(len(handoffs), 1)
        decisions = bridge.get_decisions(self.root)['decisions']
        self.assertTrue(any('Keep stdlib-only' in json.dumps(d) for d in decisions), decisions)

    def test_restore_refuses_nonempty_wrong_project_and_corruption(self):
        bridge.create_backup(self.root, self.backup)
        with self.assertRaises(ValueError):  # non-empty target without force
            bridge.restore_backup(self.root, self.backup)
        restored = bridge.restore_backup(self.root, self.backup, force=True)
        self.assertTrue(restored['ok'])
        again = bridge.restore_backup(self.root, self.backup, force=True)  # idempotent
        self.assertTrue(again['ok'])
        self.assertEqual(len(bridge.get_tasks(self.root)['tasks']), 1)
        # Wrong project: a different initialized repo has a different id.
        other = _git_repo()
        self.addCleanup(shutil.rmtree, other, True)
        installer.init_project(other, agents=['codex'])
        with self.assertRaises(ValueError):
            bridge.restore_backup(other, self.backup, force=True)
        # Corruption: flip a byte in the archived database payload.
        import zipfile as _zipfile
        bad = self.root.parent / (self.root.name + '-bad.zip')
        with _zipfile.ZipFile(self.backup) as src, _zipfile.ZipFile(bad, 'w') as dst:
            for name in src.namelist():
                data = src.read(name)
                if name.endswith('.sqlite'):
                    data = bytes([data[0] ^ 0xFF]) + data[1:]
                dst.writestr(name, data)
        with self.assertRaises(ValueError):
            bridge.restore_backup(self.root, bad, force=True)

    def test_backup_refuses_existing_output_and_is_owner_only(self):
        created = bridge.create_backup(self.root, self.backup)
        self.assertTrue(created['ok'])
        with self.assertRaises(ValueError):
            bridge.create_backup(self.root, self.backup)
        if sys.platform != 'win32':
            self.assertEqual(stat.S_IMODE(self.backup.stat().st_mode), 0o600)


class SchemaV4Test(unittest.TestCase):
    def setUp(self):
        self.root = _git_repo()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_v3_database_with_agent_checks_migrates_and_preserves_rows(self):
        # Build a schema-v3 style DB by hand (agent CHECK constraints present).
        db_dir = self.root / ".agents" / "state"
        db_dir.mkdir(parents=True)
        db_path = db_dir / "project-bridge.sqlite"
        conn = sqlite3.connect(str(db_path))
        conn.executescript(
            """
            CREATE TABLE schema_version (version INTEGER NOT NULL);
            INSERT INTO schema_version VALUES (3);
            CREATE TABLE handoffs (
              id TEXT PRIMARY KEY, from_agent TEXT NOT NULL, to_agent TEXT NOT NULL,
              type TEXT NOT NULL, task TEXT NOT NULL, title TEXT NOT NULL,
              summary TEXT NOT NULL, scope TEXT NOT NULL, priority TEXT NOT NULL,
              source_branch TEXT NOT NULL, source_head TEXT NOT NULL,
              base_commit TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL, acknowledged_at TEXT,
              event_id TEXT, session_id TEXT, project_id TEXT,
              CHECK (status IN ('pending','accepted','in_progress','completed','declined','cancelled')),
              CHECK (type IN ('review','implement','investigate','test','second_opinion')),
              CHECK (from_agent IN ('codex','opencode','agy')),
              CHECK (to_agent IN ('codex','opencode','agy')));
            CREATE TABLE handoff_results (
              id INTEGER PRIMARY KEY AUTOINCREMENT, handoff_id TEXT NOT NULL UNIQUE,
              completed_by TEXT NOT NULL, summary TEXT NOT NULL, outcome TEXT NOT NULL,
              findings TEXT NOT NULL, tests TEXT NOT NULL, recommended_action TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (handoff_id) REFERENCES handoffs(id) ON DELETE CASCADE,
              CHECK (completed_by IN ('codex','opencode','agy')));
            CREATE TABLE handoff_sequence (next_id INTEGER NOT NULL);
            INSERT INTO handoff_sequence VALUES (2);
            INSERT INTO handoffs VALUES ('H-000001','codex','agy','review','t','T','S','[]',
              'normal','main','abc',NULL,'pending','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z',
              NULL,'ev1','sess','proj');
            """
        )
        conn.commit()
        conn.close()

        self.assertEqual(bridge.db_schema_version(self.root), 4)
        preserved = bridge.get_handoffs(self.root, handoff_id="H-000001", agent="agy")
        self.assertTrue(preserved["ok"], preserved)
        self.assertEqual(preserved["handoffs"][0]["summary"], "S")

        created = bridge.request_handoff(
            self.root, "gemini-cli", "test", "t2", "T2", "verify",
            from_agent="codex")
        self.assertTrue(created["ok"], created)


class CliCallTest(unittest.TestCase):
    def setUp(self):
        self.root = _git_repo()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_call_accepts_json_argument_and_stdin(self):
        env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(self.root))
        argv_form = subprocess.run(
            [sys.executable, "-m", "project_bridge.cli", "call", "project_status",
             '{"agent":"codex"}'],
            capture_output=True, text=True, cwd=self.root, env=env, timeout=30)
        self.assertEqual(argv_form.returncode, 0, argv_form.stderr)
        self.assertIn(self.root.name, argv_form.stdout)
        stdin_form = subprocess.run(
            [sys.executable, "-m", "project_bridge.cli", "call", "project_status"],
            input='{"agent":"codex"}', capture_output=True, text=True,
            cwd=self.root, env=env, timeout=30)
        self.assertEqual(stdin_form.returncode, 0, stdin_form.stderr)
        self.assertIn(self.root.name, stdin_form.stdout)


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.root = _git_repo()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_same_second_backups_preserve_both_versions(self):
        path = self.root / "AGENTS.md"
        with patch.object(installer, "datetime") as clock:
            clock.now.return_value.strftime.return_value = "20261213-100000"
            path.write_text("before")
            first = installer._backup(self.root, [path])
            path.write_text("after")
            second = installer._backup(self.root, [path])
        self.assertEqual((first / path.name).read_text(), "before")
        self.assertEqual((second / path.name).read_text(), "after")
        self.assertIn(second.name, (second / "ROLLBACK.md").read_text())

    def test_mcp_commands_follow_install_mode(self):
        for kit in (False, True):
            result = installer.init_project(self.root, agents=["claude-code", "gemini-cli", "agy"], kit=kit)
            self.assertTrue(result["ok"], result)
            for path in (".mcp.json", ".gemini/settings.json", ".agents/mcp_config.json",
                         ".agents/plugins/project-bridge/mcp_config.json"):
                entry = json.loads((self.root / path).read_text())["mcpServers"]["project-bridge"]
                self.assertEqual(entry["command"], "sh" if kit else "bridge")
                if kit:
                    self.assertIn(".agents/scripts/bridge", entry["args"][-1])
                else:
                    self.assertEqual(entry["args"], ["mcp"])

    def test_opencode_package_mode_pins_local_resolution(self):
        result = installer.init_project(self.root, agents=["opencode"], kit=False)
        self.assertTrue(result["ok"], result)
        shared = json.loads((self.root / "opencode.json").read_text())["mcp"]["servers"]["project-bridge"]
        # The versioned entry stays PATH-based and shareable between machines.
        self.assertEqual(shared["command"], ["bridge", "mcp"])
        self.assertNotIn(sys.executable, (self.root / "opencode.json").read_text())
        # The gitignored local override pins the interpreter chosen by this init.
        local_entry = json.loads(
            (self.root / ".opencode/opencode.json").read_text())["mcp"]["servers"]["project-bridge"]
        self.assertEqual(local_entry["command"], [sys.executable, "-m", "project_bridge.cli", "mcp"])
        local_cfg = json.loads((self.root / ".agents/config/local.json").read_text())
        self.assertEqual(local_cfg["python_executable"], sys.executable)
        self.assertTrue((Path(local_cfg["pythonpath"]) / "project_bridge" / "installer.py").is_file())
        self.assertEqual(local_entry["environment"]["PYTHONPATH"], local_cfg["pythonpath"])
        for rel in (".opencode/opencode.json", ".agents/config/local.json"):
            subprocess.check_call(["git", "check-ignore", "-q", rel], cwd=self.root)
        # Re-init is idempotent, and uninstall removes the local resolution.
        second = installer.init_project(self.root, agents=["opencode"], kit=False)
        actions = {f["path"]: f["action"] for f in second["files"]}
        self.assertEqual(actions[".opencode/opencode.json"], "already-installed")
        self.assertEqual(actions[".agents/config/local.json"], "already-installed")
        removed = installer.uninstall_project(self.root, agent="opencode")
        self.assertTrue(removed["ok"], removed)
        # local.json is shared with the Codex hooks launcher: a single-agent
        # uninstall must not strand the other integration.
        self.assertTrue((self.root / ".agents/config/local.json").exists())
        local_servers = json.loads((self.root / ".opencode/opencode.json").read_text())["mcp"]["servers"]
        self.assertNotIn("project-bridge", local_servers)
        removed = installer.uninstall_project(self.root)
        self.assertTrue(removed["ok"], removed)
        self.assertFalse((self.root / ".agents/config/local.json").exists())

    def test_opencode_kit_mode_writes_no_local_resolution(self):
        fresh = _git_repo()
        self.addCleanup(shutil.rmtree, fresh, True)
        result = installer.init_project(fresh, agents=["opencode"], kit=True)
        self.assertTrue(result["ok"], result)
        self.assertFalse((fresh / ".opencode/opencode.json").exists())
        self.assertFalse((fresh / ".agents/config/local.json").exists())
        # Switching package -> kit drops the stale local MCP override.
        installer.init_project(self.root, agents=["opencode"], kit=False)
        self.assertTrue((self.root / ".opencode/opencode.json").is_file())
        installer.init_project(self.root, agents=["opencode"], kit=True)
        local_servers = json.loads((self.root / ".opencode/opencode.json").read_text())["mcp"]["servers"]
        self.assertNotIn("project-bridge", local_servers)

    def test_opencode_plugin_pristine_previous_template_updates(self):
        # The shipped 0.1.0a5 template must auto-update on re-init.
        self.assertIn("a8abfcbcd25c1ee52781ee61b3533eab63c3e04fde9443675bfc3fa2fa5a44a8",
                      installer._OPENCODE_PLUGIN_PREVIOUS_HASHES)
        installer.init_project(self.root, agents=["opencode"], kit=False)
        plugin = self.root / ".opencode/plugins/project-bridge.ts"
        previous = "// previously shipped pristine plugin\n"
        plugin.write_text(previous)
        known = frozenset({hashlib.sha256(previous.encode("utf-8")).hexdigest()})
        with patch.object(installer, "_OPENCODE_PLUGIN_PREVIOUS_HASHES", known):
            result = installer.init_project(self.root, agents=["opencode"], kit=False)
        actions = {f["path"]: f["action"] for f in result["files"]}
        self.assertEqual(actions[".opencode/plugins/project-bridge.ts"], "updated")
        template = (installer._templates() / "opencode_plugin.ts").read_text(encoding="utf-8")
        self.assertEqual(plugin.read_text(encoding="utf-8"), template)
        # A locally edited plugin is preserved as a conflict, not overwritten.
        plugin.write_text("// local edits\n")
        result = installer.init_project(self.root, agents=["opencode"], kit=False)
        actions = {f["path"]: f["action"] for f in result["files"]}
        self.assertEqual(actions[".opencode/plugins/project-bridge.ts"], "conflict")
        self.assertEqual(plugin.read_text(), "// local edits\n")

    def test_opencode_local_override_preserves_foreign_config(self):
        local = self.root / ".opencode/opencode.json"
        local.parent.mkdir(parents=True)
        local.write_text(json.dumps({
            "model": "provider/model",
            "mcp": {"servers": {"other": {"type": "local", "command": ["other-mcp"]}}},
            "custom": {"keep": True},
        }))
        result = installer.init_project(self.root, agents=["opencode"], kit=False)
        self.assertTrue(result["ok"], result)
        data = json.loads(local.read_text())
        self.assertEqual(data["model"], "provider/model")
        self.assertEqual(data["custom"], {"keep": True})
        self.assertEqual(data["mcp"]["servers"]["other"]["command"], ["other-mcp"])
        self.assertIn("project-bridge", data["mcp"]["servers"])
        installer.uninstall_project(self.root, agent="opencode")
        data = json.loads(local.read_text())
        self.assertEqual(data["model"], "provider/model")
        self.assertIn("other", data["mcp"]["servers"])
        self.assertNotIn("project-bridge", data["mcp"]["servers"])

    def test_stale_local_resolution_refreshes_and_hand_edit_is_kept(self):
        installer.init_project(self.root, agents=["opencode"], kit=False)
        cfg_path = self.root / ".agents/config/local.json"
        cfg_path.write_text(json.dumps(
            {"python_executable": "/moved/away/python", "pythonpath": "/moved/away/site-packages"}) + "\n")
        result = installer.init_project(self.root, agents=["opencode"], kit=False)
        actions = {f["path"]: f["action"] for f in result["files"]}
        self.assertEqual(actions[".agents/config/local.json"], "updated")
        entry = json.loads((self.root / ".opencode/opencode.json").read_text())["mcp"]["servers"]["project-bridge"]
        self.assertEqual(entry["command"][0], sys.executable)
        # Hand-edited (shape changed) local config is neither overwritten nor deleted.
        edited = json.dumps({"python_executable": sys.executable, "pythonpath": "/x", "custom": 1}) + "\n"
        cfg_path.write_text(edited)
        result = installer.init_project(self.root, agents=["opencode"], kit=False)
        actions = {f["path"]: f["action"] for f in result["files"]}
        self.assertEqual(actions[".agents/config/local.json"], "conflict")
        self.assertEqual(cfg_path.read_text(), edited)
        installer.uninstall_project(self.root)
        self.assertEqual(cfg_path.read_text(), edited)

    def test_codex_package_hooks_route_through_adapter_launcher(self):
        result = installer.init_project(self.root, agents=["codex"], kit=False)
        self.assertTrue(result["ok"], result)
        hooks = json.loads((self.root / ".codex/hooks.json").read_text())["hooks"]
        self.assertIn("compact", hooks["SessionStart"][0]["matcher"])
        for event in ("SessionStart", "Stop", "SessionEnd"):
            handler = hooks[event][0]["hooks"][0]
            self.assertIn(".agents/scripts/bridge-launch.py", handler["command"])
            self.assertIn("adapter codex", handler["command"])
            self.assertIn("bridge-launch.py", handler["commandWindows"])
            self.assertIn("py -3", handler["commandWindows"])
        self.assertTrue((self.root / ".agents/config/local.json").is_file())
        bootstrap = self.root / ".agents/scripts/bridge-launch.py"
        self.assertEqual(bootstrap.read_text(encoding="utf-8"),
                         (installer._templates() / "bridge_launch.py").read_text(encoding="utf-8"))
        # The versioned MCP entry stays the bare, native command.
        config = (self.root / ".codex/config.toml").read_text()
        self.assertIn('command = "bridge"', config)
        # Kit mode routes through the copied adapter and writes no local pin.
        fresh = _git_repo()
        self.addCleanup(shutil.rmtree, fresh, True)
        installer.init_project(fresh, agents=["codex"], kit=True)
        kit_hooks = json.loads((fresh / ".codex/hooks.json").read_text())["hooks"]
        self.assertIn(".agents/project-bridge/adapter.py",
                      kit_hooks["Stop"][0]["hooks"][0]["command"])
        self.assertIn("adapter.py", kit_hooks["Stop"][0]["hooks"][0]["commandWindows"])
        self.assertFalse((fresh / ".agents/scripts/bridge-launch.py").exists())
        self.assertFalse((fresh / ".agents/config/local.json").exists())

    def test_codex_hooks_pristine_previous_template_updates(self):
        self.assertIn("c6dfcb5409dcf3e7c9b01c445f41024335f3a86aa5006d257384e31a04d9dbf2",
                      installer._CODEX_HOOKS_PREVIOUS_HASHES)
        installer.init_project(self.root, agents=["codex"], kit=False)
        hooks_path = self.root / ".codex/hooks.json"
        previous = "// previously shipped pristine hooks\n"
        hooks_path.write_text(previous)
        known = frozenset({hashlib.sha256(previous.encode("utf-8")).hexdigest()})
        with patch.object(installer, "_CODEX_HOOKS_PREVIOUS_HASHES", known):
            result = installer.init_project(self.root, agents=["codex"], kit=False)
        actions = {f["path"]: f["action"] for f in result["files"]}
        self.assertEqual(actions[".codex/hooks.json"], "updated")
        self.assertIn("bridge-launch.py", hooks_path.read_text())

    @unittest.skipIf(sys.platform == 'win32', 'launcher PATH scrubbing assumes a POSIX layout')
    def test_codex_launcher_and_cli_adapter_mint_hook_receipts(self):
        installer.init_project(self.root, agents=["codex"], kit=False)
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=T', '-c', 'user.email=t@example.invalid',
                        'commit', '-qm', 'fixture'], check=True)
        env = {k: v for k, v in os.environ.items()
               if k not in ("PYTHONPATH", "PROJECT_BRIDGE_PYTHON", "PROJECT_BRIDGE_ADAPTER", "PROJECT_BRIDGE_ROOT")}
        env["PATH"] = os.defpath  # no `bridge` executable reachable
        bootstrap = str(self.root / ".agents/scripts/bridge-launch.py")
        start = subprocess.run([sys.executable, bootstrap, "adapter", "codex", "start"],
                               cwd=self.root, env=env, input='{"session_id":"hook-session"}',
                               text=True, capture_output=True, timeout=30)
        self.assertEqual(start.returncode, 0, start.stderr)
        self.assertIn(self.root.name, start.stdout)  # compact status as developer context
        stop = subprocess.run([sys.executable, bootstrap, "adapter", "codex", "stop"],
                              cwd=self.root, env=env, input='{"session_id":"hook-session"}',
                              text=True, capture_output=True, timeout=30)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertEqual(json.loads(stop.stdout), {})  # Codex Stop JSON contract
        # The PATH-bridge fallback dispatch mints the same receipt shape.
        cli_stop = subprocess.run(
            [sys.executable, "-m", "project_bridge.cli", "adapter", "codex", "stop"],
            cwd=self.root, env=dict(env, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src")),
            input='{"session_id":"hook-session"}', text=True, capture_output=True, timeout=30)
        self.assertEqual(cli_stop.returncode, 0, cli_stop.stderr)
        self.assertEqual(json.loads(cli_stop.stdout), {})
        with closing(sqlite3.connect(self.root / '.agents/state/project-bridge.sqlite')) as conn, conn:
            rows = conn.execute('SELECT component, bridge_version FROM adapter_observations').fetchall()
        self.assertEqual({r[0] for r in rows}, {'start', 'stop'})
        self.assertEqual({r[1] for r in rows}, {bridge.bridge_version()})

    def test_managed_paths_reject_symlinked_parents_and_files(self):
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external)
            state = outside / "state"
            state.mkdir()
            marker = state / "keep"
            marker.write_text("external")
            try:
                (self.root / ".agents").symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("directory symlinks unavailable")
            for operation in (lambda: installer.init_project(self.root),
                              lambda: installer.integrate_agent(self.root, "agy"),
                              lambda: installer.uninstall_project(self.root, purge_state=True)):
                result = operation()
                self.assertFalse(result["ok"], result)
                self.assertIn(".agents", result["error"])
                self.assertEqual(marker.read_text(), "external")
            self.assertFalse((outside / "config").exists())
            (self.root / ".agents").unlink()
            (self.root / ".mcp.json").symlink_to(outside / "missing")
            result = installer.init_project(self.root, agents=["claude-code"])
            self.assertFalse(result["ok"], result)
            self.assertFalse((outside / "missing").exists())
            self.assertFalse((self.root / ".agents").exists())

    def test_reinstall_keeps_mixed_hooks_and_invalid_json(self):
        installer.init_project(self.root, agents=["codex", "claude-code"])
        hook = self.root / ".codex/hooks.json"
        mixed = json.loads(hook.read_text())
        mixed["hooks"]["Custom"] = [{"command": "custom-project-bridge"}]
        hook.write_text(json.dumps(mixed))
        mcp = self.root / ".mcp.json"
        mcp.write_text('{"unfinished":')
        cfg = self.root / ".agents/config/bridge.json"
        cfg.write_text("[]")
        originals = {path: path.read_bytes() for path in (hook, mcp, cfg)}
        result = installer.init_project(self.root, agents=["codex", "claude-code", "agy"])
        conflicts = {f["path"] for f in result["files"] if f["action"] == "conflict"}
        for path, content in originals.items():
            self.assertIn(path.relative_to(self.root).as_posix(), conflicts)
            self.assertEqual(path.read_bytes(), content)

    def test_uninstall_previews_kit_and_purge_and_refuses_scoped_purge(self):
        installer.init_project(self.root, agents=["codex", "agy"], kit=True)
        marker = self.root / ".agents/state/keep"
        marker.write_text("private")
        launcher = self.root / ".agents/scripts/bridge"
        scoped = installer.uninstall_project(self.root, agent="codex", purge_state=True)
        self.assertFalse(scoped["ok"], scoped)
        self.assertTrue((self.root / ".codex/hooks.json").exists())
        preview = installer.uninstall_project(self.root, dry_run=True, purge_state=True)
        actions = {f["path"]: f["action"] for f in preview["files"]}
        self.assertEqual(actions[".agents/scripts/bridge"], "removed")
        self.assertEqual(actions[".agents/state/"], "purged")
        self.assertFalse(preview["state_purged"])
        self.assertTrue(launcher.exists())
        self.assertTrue(marker.exists())
        result = installer.uninstall_project(self.root, purge_state=True)
        self.assertEqual(result["files"], preview["files"])
        self.assertTrue(result["state_purged"])
        self.assertFalse(launcher.exists())
        self.assertFalse(marker.exists())
        self.assertFalse((self.root / ".agents/project-bridge/VERSION").exists())

    def test_backups_only_include_modified_files(self):
        config = self.root / ".mcp.json"
        config.write_text('{"unrelated": "private"}')
        installer.init_project(self.root, agents=["codex"])
        result = installer.init_project(self.root, agents=["codex"])
        self.assertIsNone(result["backup"])
        removed = installer.uninstall_project(self.root, agent="codex")
        self.assertFalse((self.root / removed["backup"] / ".mcp.json").exists())

    def test_init_dry_run_writes_nothing(self):
        result = installer.init_project(self.root, agents=["claude-code"], dry_run=True)
        self.assertTrue(result["ok"], result)
        self.assertFalse((self.root / ".mcp.json").exists())
        self.assertFalse((self.root / ".agents" / "config" / "bridge.json").exists())

    def test_uninstall_preserves_edits_and_backs_up_before_removal(self):
        installer.init_project(self.root, agents=["codex", "opencode", "agy"])
        plugin = self.root / ".opencode/plugins/project-bridge.ts"
        plugin.write_text("// local edits to project-bridge")
        hook = self.root / ".codex/hooks.json"
        original = hook.read_bytes()
        preview = installer.uninstall_project(self.root, dry_run=True)
        self.assertTrue(hook.exists())
        result = installer.uninstall_project(self.root)
        self.assertEqual(preview["files"], result["files"])
        self.assertEqual(plugin.read_text(), "// local edits to project-bridge")
        self.assertFalse(hook.exists())
        self.assertEqual((self.root / result["backup"] / ".codex/hooks.json").read_bytes(), original)
        self.assertFalse((self.root / ".agents/plugins/project-bridge/plugin.json").exists())
        for path in (".agents/state/project-bridge.sqlite", result["backup"] + "/FILES.txt"):
            subprocess.check_call(["git", "check-ignore", "-q", path], cwd=self.root)

    def test_init_then_uninstall_agent_roundtrip(self):
        result = installer.init_project(
            self.root, agents=["codex", "claude-code"], kit=True)
        self.assertTrue(result["ok"], result)
        self.assertTrue((self.root / ".mcp.json").is_file())
        self.assertTrue((self.root / ".codex" / "config.toml").is_file())
        before = (self.root / ".agents" / "config" / "bridge.json").read_text()

        removed = installer.uninstall_project(self.root, agent="claude-code")
        self.assertTrue(removed["ok"], removed)
        for path in ("AGENTS.md", ".gitignore", ".codex/config.toml"):
            self.assertIn(installer.BEGIN, (self.root / path).read_text())
        mcp = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))
        self.assertNotIn("project-bridge", mcp.get("mcpServers", {}))
        cfg = json.loads((self.root / ".agents" / "config" / "bridge.json").read_text(encoding="utf-8"))
        self.assertFalse(cfg["agents"]["claude-code"]["enabled"])
        self.assertIn("id", cfg["project"])  # identity preserved
        json.loads(before)  # sanity: original config parsed too

    def test_init_refuses_non_git_target(self):
        plain = Path(tempfile.mkdtemp(prefix="pb-nogit-"))
        try:
            result = installer.init_project(plain)
            self.assertFalse(result["ok"])
        finally:
            shutil.rmtree(plain, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
