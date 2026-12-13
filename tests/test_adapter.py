#!/usr/bin/env python3
"""Lifecycle boundary tests; simulated events, separate from real-client evidence."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from functools import lru_cache


@lru_cache(maxsize=1)
def node_command():
    # These adapter tests exercise a WSL/Linux plugin that spawns Linux Python.
    # Do not let a Windows node.exe wrapper earlier on PATH change that runtime.
    expected = 'linux' if sys.platform.startswith('linux') else 'win32'
    candidates = []
    for directory in os.environ.get('PATH', '').split(os.pathsep):
        for name in ('node', 'node.exe'):
            candidate = shutil.which(name, path=directory)
            if candidate and candidate not in candidates:
                candidates.append(candidate)
    for candidate in candidates:
        try:
            result = subprocess.run(
                [candidate, '-p', 'process.platform'],
                text=True, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and result.stdout.strip() == expected:
            return candidate
    raise unittest.SkipTest(f'no Node.js runtime for {expected} available on PATH')


def run_node_source(source):
    return subprocess.run(
        [node_command(), '--experimental-strip-types', '--input-type=module', '-e', source],
        text=True, capture_output=True, timeout=15)


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from project_bridge import bridge, installer  # noqa: E402


class AdapterTest(unittest.TestCase):
    def setUp(self):
        os.environ["PROJECT_BRIDGE_PYTHON"] = sys.executable
        self.temp = tempfile.TemporaryDirectory(prefix='pb-adapter-')
        self.root = Path(self.temp.name) / 'workspace'
        self.root.mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        result = installer.init_project(self.root, agents=['codex', 'opencode', 'agy'], kit=True)
        assert result['ok'], result
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Test', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'fixture'], check=True)

    def tearDown(self):
        self.temp.cleanup()

    def test_node_multiline_source_preserves_exact_payload(self):
        payload = 'line one\nline two\nunicode: áéí Ω 🧪\njson: {"x":1}\n\nquoted: "value"'
        platform = subprocess.run(
            [node_command(), '-p', 'process.platform'],
            text=True, capture_output=True, timeout=10)
        expected_platform = 'linux' if sys.platform.startswith('linux') else 'win32'
        self.assertEqual(platform.returncode, 0, platform.stderr)
        self.assertEqual(platform.stdout.strip(), expected_platform)
        source = (
            f'const payload = {json.dumps(payload, ensure_ascii=False)};\n'
            'process.stdout.write(payload);\n'
        )
        result = run_node_source(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, payload)

    def test_node_multiline_stdin_preserves_exact_payload(self):
        payload = 'line one\r\nline two\nunicode: áéí Ω 🧪\r\njson: {"x":1}\n\nquoted: "value"'.encode('utf-8')
        result = subprocess.run(
            [node_command(), '-e', 'process.stdin.pipe(process.stdout)'],
            input=payload, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', errors='replace'))
        self.assertEqual(result.stdout, payload)

    def test_hook_cannot_write_inherited_other_project_and_stop_is_json(self):
        other = Path(self.temp.name) / 'other'
        other.mkdir()
        env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(other))
        command = [sys.executable, str(self.root / '.agents/project-bridge/adapter.py'), 'codex', 'stop']
        result = subprocess.run(command, input='{"session_id":"session-A"}', text=True, capture_output=True, env=env, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertFalse((other / '.agents').exists())
        with closing(sqlite3.connect(self.root / '.agents/state/project-bridge.sqlite')) as conn, conn:
            self.assertEqual(conn.execute('SELECT session_id FROM adapter_observations').fetchone()[0], 'session-A')

    def test_plugin_setup_and_idle_close_stdin(self):
        module = (self.root / '.opencode/plugins/project-bridge.ts').as_uri()
        # A real Node/Python process boundary with a simulated OpenCode event.
        source = f'''import plugin from {json.dumps(module)};
const cleanup = await plugin.setup({{
  location: {{directory: {json.dumps(str(self.root))}}},
  event: {{async *subscribe() {{yield {{type:"session.idle",sessionID:"simulated-idle"}}}}}}
}});
await new Promise(resolve => setTimeout(resolve, 2000));
cleanup();
'''
        result = run_node_source(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(self.root / '.agents/state/project-bridge.sqlite')) as conn, conn:
            self.assertEqual(set(r[0] for r in conn.execute('SELECT component FROM adapter_observations')), {'plugin', 'idle'})

    def test_probe_run_leaves_no_receipt(self):
        env = dict(os.environ, PROJECT_BRIDGE_PROBE='1')
        result = subprocess.run([sys.executable, str(self.root / '.agents/project-bridge/adapter.py'), 'codex', 'stop'],
                                input='{"session_id":"probe-session"}', text=True, capture_output=True, env=env, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(self.root / '.agents/state/project-bridge.sqlite')) as conn, conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM adapter_observations').fetchone()[0], 0)

    def test_cached_plugin_cannot_credit_changed_source(self):
        module = self.root / '.opencode/plugins/project-bridge.ts'
        source = f'''import plugin from {json.dumps(module.as_uri())};
import {{appendFileSync}} from 'node:fs';
appendFileSync({json.dumps(str(module))}, '\\n// updated on disk\\n');
try {{
  await plugin.setup({{location: {{directory: {json.dumps(str(self.root))}}}, event: {{async *subscribe() {{}}}}}});
  process.exitCode = 1;
}} catch {{}}
'''
        result = run_node_source(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / '.agents/state/project-bridge.sqlite').exists())


    @unittest.skipIf(sys.platform == 'win32', 'isolated-install harness assumes a POSIX PATH/python3 layout')
    def test_package_mode_isolated_install_plugin_and_mcp_share_one_bridge(self):
        # Regression: with uv/pipx-style isolated installs the system python3
        # cannot import project_bridge and OpenCode's PATH may lack `bridge`
        # entirely. Package mode must resolve both plugin and MCP through
        # the per-machine local config written by init, and the receipts
        # they mint must carry one and the same bridge version.
        scrub_keys = ('PROJECT_BRIDGE_PYTHON', 'PROJECT_BRIDGE_ADAPTER', 'PYTHONPATH', 'PROJECT_BRIDGE_ROOT')
        saved = {key: os.environ.pop(key, None) for key in scrub_keys}
        saved_path = os.environ.get('PATH', '')
        root = Path(self.temp.name) / 'pkg-workspace'
        root.mkdir(parents=True)
        try:
            bare_env = {k: v for k, v in os.environ.items() if k not in scrub_keys}
            probe = subprocess.run([sys.executable, '-c', 'import project_bridge'],
                                   cwd=root, capture_output=True, text=True, env=bare_env, timeout=15)
            if probe.returncode == 0:
                self.skipTest('bare interpreter can import project_bridge; isolation precondition unavailable')
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            result = installer.init_project(root, agents=['opencode'], kit=False)
            self.assertTrue(result['ok'], result)
            subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(root), '-c', 'user.name=Test', '-c', 'user.email=t@example.invalid',
                            'commit', '-qm', 'fixture'], check=True)
            # No `bridge` executable directory on PATH, no PYTHONPATH: plugin
            # setup (boot + idle) must still reach the chosen installation.
            node_command()  # resolve (and cache) Node before PATH is scrubbed
            os.environ['PATH'] = os.defpath
            module = (root / '.opencode/plugins/project-bridge.ts').as_uri()
            source = f'''import plugin from {json.dumps(module)};
const cleanup = await plugin.setup({{
  location: {{directory: {json.dumps(str(root))}}},
  event: {{async *subscribe() {{yield {{type:"session.idle",sessionID:"isolated-idle"}}}}}}
}});
await new Promise(resolve => setTimeout(resolve, 2000));
cleanup();
'''
            node_result = run_node_source(source)
            self.assertEqual(node_result.returncode, 0, node_result.stderr)
            # MCP through the local override command, same scrubbed process env.
            entry = json.loads((root / '.opencode/opencode.json').read_text())['mcp']['servers']['project-bridge']
            env = dict(os.environ)
            env.update(entry.get('environment', {}))
            env.update(PROJECT_BRIDGE_ROOT=str(root), PROJECT_BRIDGE_AGENT='opencode')
            requests = [
                {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                 'params': {'protocolVersion': '2024-11-05', 'capabilities': {},
                            'clientInfo': {'name': 'opencode', 'version': 'test'}}},
                {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                 'params': {'name': 'project_status', 'arguments': {}}},
            ]
            mcp_result = subprocess.run(entry['command'], cwd=root, env=env, input='\n'.join(
                json.dumps(r) for r in requests) + '\n', text=True, capture_output=True, timeout=30)
            self.assertEqual(mcp_result.returncode, 0, mcp_result.stderr)
            responses = {r['id']: r for r in (json.loads(line) for line in mcp_result.stdout.splitlines()) if 'id' in r}
            self.assertFalse(responses[2]['result'].get('isError'), responses[2])
            self.assertEqual(responses[1]['result']['serverInfo']['version'], bridge.bridge_version())
            with closing(sqlite3.connect(root / '.agents/state/project-bridge.sqlite')) as conn, conn:
                rows = conn.execute('SELECT component, bridge_version FROM adapter_observations').fetchall()
            by_component = {}
            for component, version in rows:
                by_component.setdefault(component, version)
            self.assertEqual(set(by_component), {'plugin', 'idle', 'mcp'}, rows)
            # One installation, one version: plugin and MCP agree.
            self.assertEqual(set(by_component.values()), {bridge.bridge_version()})
        finally:
            os.environ['PATH'] = saved_path
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


if __name__ == '__main__':
    unittest.main(verbosity=2)
