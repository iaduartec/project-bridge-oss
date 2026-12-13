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
from project_bridge import installer  # noqa: E402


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


if __name__ == '__main__':
    unittest.main(verbosity=2)
