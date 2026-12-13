#!/usr/bin/env python3
"""Negative doctor tests; these are backend/adapter tests, not real client tests."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from project_bridge import bridge, doctor, installer  # noqa: E402


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='pb-doctor-')
        self.root = Path(self.temp.name)
        doctor.run(self.root, ['git', 'init', '-q'])
        result = installer.init_project(self.root, agents=['codex', 'opencode', 'agy'], kit=True)
        assert result['ok'], result

    def tearDown(self):
        self.temp.cleanup()

    def test_empty_version_output_is_not_client_evidence(self):
        with patch.object(doctor, 'run', return_value=(0, '  ')), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.executable'), 'WARN')

    def test_present_files_are_not_operation_pass(self):
        checks = doctor.check(self.root, live=False)
        self.assertTrue(all(c['status'] == 'UNVERIFIED' for c in checks if c['component'].endswith('.operation')))

    def test_disabled_agent_is_pass_not_checked(self):
        path = self.root / '.agents/config/bridge.json'
        data = json.loads(path.read_text())
        data['agents']['agy']['enabled'] = False
        path.write_text(json.dumps(data))
        self.assertIn({'status': 'PASS', 'component': 'agy.enabled', 'detail': 'disabled by project config; not checked'}, doctor.check(self.root, live=False))

    def test_empty_codex_handler_is_configuration_failure(self):
        path = self.root / '.codex/hooks.json'
        data = json.loads(path.read_text())
        data['hooks']['Stop'][0]['hooks'] = []
        path.write_text(json.dumps(data))
        checks = doctor.check(self.root, live=False)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.configuration'), 'FAIL')

    def test_empty_agy_command_is_configuration_failure(self):
        path = self.root / '.agents/hooks.json'
        data = json.loads(path.read_text())
        data['project-bridge-autorecord']['Stop'][0]['command'] = ''
        path.write_text(json.dumps(data))
        checks = doctor.check(self.root, live=False)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'agy.configuration'), 'FAIL')

    def test_additional_active_bridge_plugin_is_visible(self):
        def runtime(root, argv, timeout=15):
            if argv[:4] == ['opencode', 'api', 'GET', '/api/plugin']:
                return 0, json.dumps({'location': {'directory': str(root)}, 'data': [
                    {'id': 'project-bridge-workspace', 'source': {'path': str(root / '.opencode/plugins/project-bridge.ts')}, 'state': {'status': 'active'}},
                    {'id': 'project-bridge', 'source': {'path': '/ancestor/.opencode/plugins/project-bridge.ts'}, 'state': {'status': 'active'}},
                ]})
            if argv[-1:] == ['--version']:
                return 0, 'opencode v2.0.20' if argv[0] == 'opencode' else 'test-version'
            return 1, ''
        with patch.object(doctor, 'run', side_effect=runtime), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root)
        self.assertTrue(any(c['component'] == 'opencode.plugin.duplicates' and c['status'] == 'WARN' for c in checks), checks)

    def test_empty_codex_discovery_response_is_not_recognized(self):
        with patch.object(doctor, 'run', return_value=(0, '{}')), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.discovery'), 'FAIL')

    def test_runtime_probe_binds_pwd_to_target_root(self):
        with patch.dict(os.environ, {'PWD': '/wrong/caller'}):
            rc, out = doctor.run(self.root, [sys.executable, '-c',
                                           'import os,json; print(json.dumps([os.getcwd(),os.environ.get("PWD")]))'])
        self.assertEqual(rc, 0)
        got = json.loads(out)
        # Physical cwd resolves symlinks (e.g. macOS /var -> /private/var).
        self.assertEqual([str(Path(got[0]).resolve()), str(Path(got[1]).resolve())],
                         [str(self.root.resolve()), str(self.root.resolve())])

    def test_receipt_expires_after_adapter_change(self):
        bridge.observe_adapter(self.root, 'codex', 'stop', session_id='test-simulated')
        # Simulated receipt, not certification: exercise live-mode hash expiry.
        with patch.object(doctor, 'run', return_value=(0, bridge.client_runtime_version('codex'))), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root, live=True)
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.stop.operation'), 'PASS')
            with (self.root / '.codex/config.toml').open('a') as output:
                output.write('\n# updated adapter configuration\n')
            checks = doctor.check(self.root, live=True)
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.stop.operation'), 'UNVERIFIED')

    def test_plugin_load_receipt_does_not_certify_opencode_operation(self):
        version = bridge.client_runtime_version('opencode')
        bridge.observe_adapter(self.root, 'opencode', 'plugin', session_id='real-session')
        with patch.object(doctor, 'run', return_value=(0, version)), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root, live=True)
            self.assertNotIn('opencode.plugin.operation', [c['component'] for c in checks])
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.closure.operation'), 'UNVERIFIED')
            bridge.observe_adapter(self.root, 'opencode', 'idle', session_id='real-session')
            checks = doctor.check(self.root, live=True)
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.closure.operation'), 'PASS')

    def test_mixed_plugin_and_mcp_versions_are_not_credited_together(self):
        # Plugin/idle and MCP receipts minted by different Bridge versions
        # must never combine into one certified OpenCode integration.
        version = bridge.client_runtime_version('opencode')
        current = bridge.bridge_version()
        bridge.observe_adapter(self.root, 'opencode', 'mcp', session_id='real-session',
                               detail={'client_name': 'opencode'}, loaded_bridge_version=current)
        bridge.observe_adapter(self.root, 'opencode', 'idle', session_id='real-session',
                               loaded_bridge_version='0.0.0-old')
        with patch.object(doctor, 'run', return_value=(0, version)), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root, live=True)
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.mcp.operation'), 'PASS')
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.closure.operation'), 'UNVERIFIED')
            self.assertNotEqual(next(c['status'] for c in checks if c['component'] == 'opencode.configuration'), 'PASS')
            # Reverse skew: fresh idle, stale MCP.
            bridge.observe_adapter(self.root, 'opencode', 'idle', session_id='real-session',
                                   loaded_bridge_version=current)
            bridge.observe_adapter(self.root, 'opencode', 'mcp', session_id='real-session',
                                   detail={'client_name': 'opencode'}, loaded_bridge_version='0.0.0-old')
            checks = doctor.check(self.root, live=True)
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.closure.operation'), 'PASS')
            self.assertEqual(next(c['status'] for c in checks if c['component'] == 'opencode.mcp.operation'), 'UNVERIFIED')
            self.assertNotEqual(next(c['status'] for c in checks if c['component'] == 'opencode.configuration'), 'PASS')

    def test_doctor_probes_local_opencode_override_not_shared_entry(self):
        with tempfile.TemporaryDirectory(prefix='pb-doctor-pkg-') as temp:
            root = Path(temp)
            doctor.run(root, ['git', 'init', '-q'])
            result = installer.init_project(root, agents=['opencode'], kit=False)
            assert result['ok'], result
            captured = {}

            def runtime(_root, argv, timeout=15):
                return (0, 'opencode v2.5.1') if argv[-1:] == ['--version'] else (1, '')

            def probe(_root, _agent, mcp):
                captured['mcp'] = mcp
                return True

            with patch.object(doctor, 'run', side_effect=runtime), patch.object(doctor, 'probe_mcp', side_effect=probe):
                doctor.check(root, live=True)
            self.assertEqual(captured['mcp']['command'], [sys.executable, '-m', 'project_bridge.cli', 'mcp'])
            self.assertEqual(captured['mcp']['environment']['PYTHONPATH'],
                             json.loads((root / '.agents/config/local.json').read_text())['pythonpath'])

    def test_hook_syntax_check_is_skipped_without_sh(self):
        # Native Windows has no POSIX sh: shape-valid handlers must not fail
        # configuration merely because `sh -n` cannot run there.
        handlers = [{'type': 'command', 'command': 'bridge context'}]
        with patch.object(doctor.shutil, 'which', return_value=None):
            self.assertTrue(doctor.command_handlers_valid(handlers))
            self.assertTrue(doctor.codex_event_valid([{'matcher': 'startup', 'hooks': handlers}]))
        with patch.object(doctor.shutil, 'which', return_value='/bin/sh'):
            self.assertTrue(doctor.command_handlers_valid(handlers))
            self.assertFalse(doctor.command_handlers_valid([{'type': 'command', 'command': 'if ('}]))

    def test_codex_invalid_matcher_or_session_end_fails_configuration(self):
        hooks_path = self.root / '.codex/hooks.json'
        original = hooks_path.read_text()
        hooks = json.loads(original)
        hooks['hooks']['SessionStart'][0]['matcher'] = '(['
        hooks_path.write_text(json.dumps(hooks))
        checks = doctor.check(self.root, live=False)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.configuration'), 'FAIL')
        hooks = json.loads(original)
        hooks['hooks']['SessionEnd'][0]['hooks'][0]['command'] = ''
        hooks_path.write_text(json.dumps(hooks))
        checks = doctor.check(self.root, live=False)
        self.assertEqual(next(c['status'] for c in checks if c['component'] == 'codex.configuration'), 'FAIL')

    @unittest.skipIf(sys.platform == 'win32', 'PATH-divergence harness assumes a POSIX layout')
    def test_install_consistency_warns_when_path_bridge_is_another_version(self):
        with tempfile.TemporaryDirectory(prefix='pb-doctor-consistency-') as temp:
            root = Path(temp)
            doctor.run(root, ['git', 'init', '-q'])
            result = installer.init_project(root, agents=['codex'], kit=False)
            assert result['ok'], result
            fake_bin = root / 'fake-bin'
            fake_bin.mkdir()
            fake = fake_bin / 'bridge'
            fake.write_text(f'#!{sys.executable}\n'
                            'print("Project Bridge 0.0.0-old (schema 4)")\n')
            fake.chmod(0o755)

            def runtime(_root, argv, timeout=15):
                if argv[-1:] == ['version']:
                    return 0, 'Project Bridge 0.0.0-old (schema 4)'
                if argv[-1:] == ['--version']:
                    return 0, 'test-version'
                return 1, ''

            env = {'PATH': os.pathsep.join([str(fake_bin), *os.defpath.split(os.pathsep)])}
            with patch.dict(os.environ, env), \
                    patch.object(doctor, 'run', side_effect=runtime), \
                    patch.object(doctor, 'probe_mcp', return_value=True):
                checks = doctor.check(root, live=True)
            warning = next(c for c in checks if c['component'] == 'codex.install-consistency')
            self.assertEqual(warning['status'], 'WARN')
            self.assertIn('0.0.0-old', warning['detail'])
            self.assertIn(bridge.bridge_version(), warning['detail'])

    @unittest.skipIf(sys.platform == 'win32', 'copied-interpreter harness assumes a POSIX layout')
    def test_mcp_probe_accepts_interpreter_path_with_spaces_and_unicode(self):
        spaced = Path(self.temp.name) / 'tool env á'
        spaced.mkdir()
        python = spaced / 'python'
        shutil.copy2(Path(sys.executable).resolve(), python)
        python.chmod(0o755)
        src = str(Path(__file__).resolve().parent.parent / 'src')
        mcp = {'command': [str(python), '-m', 'project_bridge.cli', 'mcp'],
               'env': {'PROJECT_BRIDGE_AGENT': 'codex', 'PYTHONPATH': src}}
        self.assertTrue(doctor.probe_mcp(self.root, 'codex', mcp))

    def closure_status_with_equal_timestamps(self, receipts):
        # Simulated receipts reproduce a real WSL idle/CLI timestamp collision.
        version = bridge.client_runtime_version('opencode')
        for component, current in receipts:
            bridge.observe_adapter(self.root, 'opencode', component,
                                   session_id='simulated-tie',
                                   loaded_config_hash=None if current else 'stale-adapter')
        with closing(bridge.connect(self.root)) as conn, conn:
            stamp = conn.execute('SELECT observed_at FROM adapter_observations LIMIT 1').fetchone()[0]
            conn.execute('UPDATE adapter_observations SET observed_at=?', (stamp,))
        with patch.object(doctor, 'run', return_value=(0, version)), patch.object(doctor, 'probe_mcp', return_value=True):
            checks = doctor.check(self.root, live=True)
        return next(c['status'] for c in checks if c['component'] == 'opencode.closure.operation')

    def test_latest_cli_closure_wins_equal_timestamp_stale_idle(self):
        self.assertEqual(self.closure_status_with_equal_timestamps([
            ('idle', False), ('cli_stop', True),
        ]), 'PASS')

    def test_latest_stale_idle_cannot_use_equal_timestamp_old_closure(self):
        self.assertEqual(self.closure_status_with_equal_timestamps([
            ('cli_stop', True), ('idle', False),
        ]), 'UNVERIFIED')

    @unittest.skipIf(sys.platform == 'win32', 'kit-mode MCP probe uses POSIX sh -c; unsupported on native Windows')
    def test_broken_mcp_command_is_fail_without_certifying_client(self):
        mcp = {'command': ['python3', '/does-not-exist/bridge.py']}
        self.assertFalse(doctor.probe_mcp(self.root, 'agy', mcp))
        valid = json.loads((self.root / '.agents/mcp_config.json').read_text())['mcpServers']['project-bridge']
        self.assertTrue(doctor.probe_mcp(self.root, 'agy', valid))
        conn = bridge.connect(self.root)
        try:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM adapter_observations').fetchone()[0], 0)
        finally:
            conn.close()

    def test_unavailable_storage_is_fail(self):
        shutil.rmtree(self.root / '.agents/state')
        (self.root / '.agents/state').write_text('blocked')
        checks = doctor.check(self.root, live=False)
        self.assertEqual(checks[0 if checks[0]['status'] == 'FAIL' else 1]['status'], 'FAIL')


if __name__ == '__main__':
    unittest.main(verbosity=2)
