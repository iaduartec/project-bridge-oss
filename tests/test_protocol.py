#!/usr/bin/env python3
"""Project Bridge protocol regression tests (isolated Git repos and SQLite DBs)."""

import json
import shutil
import sqlite3
import subprocess
import os
import sys
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from project_bridge import bridge  # noqa: E402
try:
    from test_bridge import fresh_root  # noqa: E402
except ImportError:  # python -m unittest tests.test_protocol from repo root
    from tests.test_bridge import fresh_root  # noqa: E402


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        self.root = fresh_root()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_mcp_version_is_per_request(self):
        from project_bridge import server

        def request(method, **params):
            return server.handle({"jsonrpc": "2.0", "id": 5, "method": method, "params": params})

        key = "io.modelcontextprotocol/protocolVersion"
        meta = {key: "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
        self.assertEqual(request("server/discover", _meta={key: meta[key]})["error"]["code"], -32602)
        discovery = request("server/discover", _meta=meta)["result"]
        self.assertIn(meta[key], discovery["supportedVersions"])
        self.assertEqual(discovery["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "project-bridge")
        listing = request("tools/list", _meta=meta)["result"]
        for result in (discovery, listing):
            self.assertEqual(result["cacheScope"], "private")
            self.assertEqual(result["ttlMs"], 0)
            self.assertEqual(result["resultType"], "complete")
        with patch.object(server, "call_tool", return_value={"content": []}) as call:
            error = request("tools/call", _meta={key: "unknown"})["error"]
            self.assertEqual(error["code"], -32022)
            self.assertEqual(error["data"]["requested"], "unknown")
            self.assertEqual(error["data"]["supported"], discovery["supportedVersions"])
            call.assert_not_called()
            self.assertEqual(request("tools/call", name="project_status", _meta=meta)["result"]["resultType"], "complete")
        self.assertNotIn("resultType", request("tools/list")["result"])
        for version in server.LEGACY_PROTOCOL_VERSIONS:
            self.assertEqual(request("initialize", protocolVersion=version)["result"]["protocolVersion"], version)
        self.assertEqual(request("initialize", protocolVersion="unknown")["result"]["protocolVersion"], "2025-11-25")

    def test_tools_list_carries_read_only_annotations(self):
        from project_bridge import server
        listing = server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/list", "params": {}})["result"]["tools"]
        by_name = {tool["name"]: tool for tool in listing}
        self.assertEqual(len(by_name), 16)
        for name in server.READ_ONLY_TOOLS:
            self.assertEqual(by_name[name]["annotations"], {"readOnlyHint": True, "destructiveHint": False}, name)
        for name, tool in by_name.items():
            if name not in server.READ_ONLY_TOOLS:
                self.assertEqual(tool["annotations"], {"readOnlyHint": False}, name)

    def test_malformed_calls_never_dispatch(self):
        from project_bridge import server
        req = {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "claim_task"}}
        with patch.object(server, "call_tool") as call:
            self.assertIsNone(server.handle(req))
            for params in ([], {"name": "nonexistent"}, {"name": "claim_task", "arguments": []}):
                self.assertEqual(server.handle(dict(req, id=1, params=params))["error"]["code"], -32602)
            call.assert_not_called()

    def test_state_cannot_follow_directory_links(self):
        other = self.root / "other"
        other.mkdir()
        state = self.root / ".agents/state"
        state.parent.mkdir(exist_ok=True)
        if state.exists():
            state.rename(self.root / "old-state")
        try:
            state.symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        with self.assertRaises(ValueError):
            bridge.connect(self.root)
        self.assertEqual(list(other.iterdir()), [])

    def test_secret_values_are_redacted_before_assignment_matching(self):
        for value in ("Authorization: Bearer syntheticABC123456", "password=synthetic"):
            self.assertNotIn("synthetic", bridge._sanitize_str(value))
            self.assertNotIn("synthetic", str(bridge._sanitize_list([value])))

    def test_simultaneous_claim_and_session_ownership(self):
        barrier = Barrier(2)

        def claim(agent, session):
            barrier.wait()
            return bridge.claim_task(self.root, "same-task", ["README.md"], agent, session_id=session)

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(claim, "codex", "c-1")
            b = pool.submit(claim, "opencode", "o-1")
            results = [a.result(), b.result()]
        self.assertEqual(sum(bool(r["ok"]) for r in results), 1, results)
        self.assertEqual(sum(bool(r.get("conflict")) for r in results), 1, results)
        self.assertEqual(len(bridge.active_tasks(self.root)["tasks"]), 1)
        winner = next(r for r in results if r["ok"])
        renewed = bridge.claim_task(self.root, "same-task", ["README.md"], winner["agent"], session_id=winner["session_id"])
        self.assertTrue(renewed["renewed"])
        self.assertEqual(renewed["claim_id"], winner["claim_id"])
        denied = bridge.release_task(self.root, "same-task", winner["agent"], session_id="other-session")
        self.assertEqual(denied["released"], 0)

    def test_missing_session_cannot_claim_and_same_agent_sessions_conflict(self):
        with patch.dict('os.environ', {}, clear=True):
            self.assertFalse(bridge.claim_task(self.root, 'missing', agent='opencode')['ok'])
        self.assertTrue(bridge.claim_task(self.root, 'shared', agent='opencode', session_id='first')['ok'])
        self.assertFalse(bridge.claim_task(self.root, 'shared', agent='opencode', session_id='second')['ok'])

    def test_symlink_alias_cannot_bypass_scope_ownership(self):
        (self.root / 'src').mkdir()
        (self.root / 'alias').symlink_to('src', target_is_directory=True)
        first = bridge.claim_task(self.root, 'first', ['src/file.py'], 'codex', session_id='c-1')
        self.assertTrue(first['ok'])
        second = bridge.claim_task(self.root, 'second', ['alias/file.py'], 'opencode', session_id='o-1')
        self.assertFalse(second['ok'], second)
        self.assertTrue(second['conflict'])

    def test_existing_lexical_alias_claim_still_blocks_canonical_path(self):
        (self.root / 'src').mkdir()
        (self.root / 'alias').symlink_to('src', target_is_directory=True)
        first = bridge.claim_task(self.root, 'first', ['alias/file.py'], 'codex', session_id='c-1')
        # Simulate a stored claim from the previous lexical-path implementation.
        with closing(bridge.connect(self.root)) as conn, conn:
            conn.execute('UPDATE claims SET scope=? WHERE id=?', (json.dumps(['alias/file.py']), first['claim_id']))
        second = bridge.claim_task(self.root, 'second', ['src/file.py'], 'agy', session_id='a-1')
        self.assertFalse(second['ok'], second)

    def test_repository_root_symlink_scope_is_rejected(self):
        (self.root / 'alias').symlink_to('.', target_is_directory=True)
        result = bridge.claim_task(self.root, 'root-alias', ['alias'], 'codex', session_id='c-1')
        self.assertFalse(result['ok'], result)

    def test_legacy_repository_root_alias_blocks_all_source_scopes(self):
        (self.root / 'alias').symlink_to('.', target_is_directory=True)
        first = bridge.claim_task(self.root, 'first', ['README.md'], 'codex', session_id='c-1')
        with closing(bridge.connect(self.root)) as conn, conn:
            conn.execute('UPDATE claims SET scope=? WHERE id=?', (json.dumps(['alias']), first['claim_id']))
        second = bridge.claim_task(self.root, 'second', ['src/file.py'], 'agy', session_id='a-1')
        self.assertFalse(second['ok'], second)

    def test_summary_prioritizes_own_tasks_and_limits_utf8_bytes(self):
        bridge.claim_task(self.root, 'my-task', agent='codex', session_id='c-1')
        bridge.update_task(self.root, 'my-task', 'blocked', 'codex', 'c-1', next_action='Revisar conexión')
        for i in range(8):
            bridge.claim_task(self.root, f'other-{i}', agent='opencode', session_id='o-1')
        with patch.dict(os.environ, {'PROJECT_BRIDGE_AGENT':'codex'}):
            self.assertEqual(bridge.project_status(self.root)['own_tasks'][0]['task'], 'my-task')
            summary = bridge.compact_status_text(self.root)
            self.assertIn('my-task', summary)
            self.assertIn('Revisar conexión', summary)
        config = self.root / '.agents/config/bridge.json'
        data = json.loads(config.read_text())
        data['project'] = {'id':'unicode', 'name':'界' * 300}
        data['bridge'] = {'status_max_bytes':512}
        config.write_text(json.dumps(data))
        self.assertLessEqual(len(bridge.compact_status_text(self.root).encode('utf-8')), 512)

    def test_expired_outcome_and_new_claim_generation(self):
        first = bridge.claim_task(self.root, 'generation', agent='codex', session_id='first')
        bridge.update_task(self.root, 'generation', 'active', 'codex', 'first')
        with closing(sqlite3.connect(self.root / '.agents/state/project-bridge.sqlite')) as conn, conn:
            conn.execute("UPDATE claims SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (first['claim_id'],))
        self.assertEqual(bridge.get_tasks(self.root)['tasks'][0]['status'], 'abandoned')
        bridge.claim_task(self.root, 'generation', agent='codex', session_id='second')
        self.assertTrue(bridge.update_task(self.root, 'generation', 'verified', 'codex', 'second', tests=['passed'])['ok'])
        bridge.claim_task(self.root, 'generation', agent='codex', session_id='third')
        self.assertTrue(bridge.update_task(self.root, 'generation', 'declared_completed', 'codex', 'third')['ok'])

    def test_duplicate_events_and_auto_snapshot(self):
        first = bridge.record_change(self.root, agent="codex", summary="one", event_id="event-1", session_id="c-1")
        duplicate = bridge.record_change(self.root, agent="codex", summary="one", event_id="event-1", session_id="c-1")
        self.assertEqual(first["id"], duplicate["id"])
        self.assertTrue(duplicate["duplicate"])
        (self.root / "README.md").write_text("modified\n")
        first_auto = bridge.record_change(self.root, agent="codex", auto=True)
        second_auto = bridge.record_change(self.root, agent="codex", auto=True)
        self.assertEqual(first_auto["id"], second_auto["id"])
        self.assertTrue(second_auto["duplicate"])
        self.assertEqual(bridge.recent_changes(self.root, limit=10)["count"], 2)
        h1 = bridge.request_handoff(self.root, "opencode", "review", "same-task", "Review", "Check change", from_agent="codex", event_id="handoff-1")
        h2 = bridge.request_handoff(self.root, "opencode", "review", "same-task", "Review", "Check change", from_agent="codex", event_id="handoff-1")
        self.assertEqual(h1["handoff"]["id"], h2["handoff"]["id"])
        self.assertTrue(h2["duplicate"])

    def test_task_outcome_and_stale_verification(self):
        claim = bridge.claim_task(self.root, "task", ["README.md"], "agy", session_id="agy-1")
        self.assertTrue(claim["ok"])
        blocked = bridge.update_task(self.root, "task", "blocked", "agy", "agy-1", issues=["waiting"], next_action="retry")
        self.assertTrue(blocked["ok"])
        self.assertEqual(bridge.get_tasks(self.root)["tasks"][0]["status"], "blocked")
        no_evidence = bridge.update_task(self.root, "task", "verified", "agy", "agy-1")
        self.assertFalse(no_evidence["ok"])
        verified = bridge.update_task(self.root, "task", "verified", "agy", "agy-1", tests=["unit test passed"])
        self.assertTrue(verified["ok"])
        self.assertEqual(bridge.get_tasks(self.root)["tasks"][0]["status"], "verified")
        (self.root / "README.md").write_text("new source\n")
        self.assertEqual(bridge.get_tasks(self.root)["tasks"][0]["status"], "verification_stale")

    def test_abandoned_recovery_and_project_id(self):
        config = self.root / ".agents/config/bridge.json"
        data = json.loads(config.read_text())
        data["project"] = {"id": "stable-id", "name": "renamed-project"}
        config.write_text(json.dumps(data))
        claim = bridge.claim_task(self.root, "recover", ["README.md"], "codex", session_id="c-1")
        db = self.root / ".agents/state/project-bridge.sqlite"
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("UPDATE claims SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (claim["claim_id"],))
        self.assertEqual(bridge.get_tasks(self.root)["tasks"][0]["status"], "abandoned")
        recovered = bridge.claim_task(self.root, "recover", ["README.md"], "opencode", session_id="o-2")
        self.assertTrue(recovered["ok"])
        states = [row["status"] for row in bridge.get_tasks(self.root)["tasks"]]
        self.assertEqual(states[:2], ["active", "abandoned"])
        self.assertEqual(bridge.get_tasks(self.root)["project_id"], "stable-id")
        self.assertEqual(bridge.project_status(self.root)["project_id"], "stable-id")

    def test_storage_failure_is_visible(self):
        state = self.root / ".agents/state"
        state.mkdir()
        state.rmdir()
        state.write_text("unavailable")
        with self.assertRaises(OSError):
            bridge.connect(self.root)

    def test_git_failure_cannot_certify_revision(self):
        bridge.claim_task(self.root, "verify-git", agent="codex", session_id="c-1")
        self.assertTrue(bridge.update_task(self.root, "verify-git", "verified", "codex", "c-1", tests=["passed"])["ok"])
        (self.root / ".git").rename(self.root / ".git.off")
        self.assertEqual(bridge.get_tasks(self.root)["tasks"][0]["status"], "verification_unverified")
        bridge.claim_task(self.root, "new-verify", agent="opencode", session_id="o-1")
        result = bridge.update_task(self.root, "new-verify", "verified", "opencode", "o-1", tests=["passed"])
        self.assertFalse(result["ok"])
        with self.assertRaises(RuntimeError):
            bridge.record_change(self.root, agent="codex", auto=True)

    def test_mcp_receipt_requires_handshake_and_excludes_probe(self):
        env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(self.root), PROJECT_BRIDGE_AGENT="codex")
        call = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "project_status", "arguments": {}}}) + "\n"
        initialized = lambda name: json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": name, "version": "test"}}}) + "\n" + call
        env["PROJECT_BRIDGE_PROBE"] = "1"
        probe = subprocess.run([sys.executable, str(Path(bridge.__file__).resolve().parent / "server.py")], input=initialized("codex"),
                               capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertFalse(json.loads(probe.stdout.splitlines()[-1])["result"]["isError"])
        with closing(bridge.connect(self.root)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM adapter_observations").fetchone()[0], 0)
        env.pop("PROJECT_BRIDGE_PROBE")
        no_handshake = subprocess.run([sys.executable, str(Path(bridge.__file__).resolve().parent / "server.py")], input=call,
                                      capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(no_handshake.returncode, 0, no_handshake.stderr)
        with closing(bridge.connect(self.root)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM adapter_observations").fetchone()[0], 0)
        harness = subprocess.run([sys.executable, str(Path(bridge.__file__).resolve().parent / "server.py")], input=initialized("test-harness"),
                                 capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(harness.returncode, 0, harness.stderr)
        with closing(bridge.connect(self.root)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM adapter_observations").fetchone()[0], 0)
        live = subprocess.run([sys.executable, str(Path(bridge.__file__).resolve().parent / "server.py")], input=initialized("codex"),
                              capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(live.returncode, 0, live.stderr)
        self.assertFalse(json.loads(live.stdout.splitlines()[-1])["result"]["isError"])
        with closing(bridge.connect(self.root)) as conn:
            row = conn.execute("SELECT agent,component,config_hash,detail FROM adapter_observations").fetchone()
        self.assertEqual((row["agent"], row["component"]), ("codex", "mcp"))
        self.assertEqual(json.loads(row["detail"])["client_name"], "codex")
        self.assertEqual(row["config_hash"], bridge.adapter_config_hash(self.root, "codex"))

    def test_cli_call_recovers_without_client_receipt(self):
        env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(self.root), PROJECT_BRIDGE_AGENT="codex")
        request = json.dumps({"name": "project_status", "arguments": {}})
        result = subprocess.run([sys.executable, "-m", "project_bridge.bridge", "call"],
                                input=request, capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["project"], self.root.name)
        with closing(bridge.connect(self.root)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM adapter_observations").fetchone()[0], 0)

    def test_persistent_mcp_receipt_does_not_credit_new_disk_code(self):
        target = self.root / '.agents/project-bridge'
        target.mkdir(parents=True, exist_ok=True)
        pkg_dir = Path(bridge.__file__).resolve().parent
        for name in ('bridge.py', 'server.py'):
            shutil.copy(pkg_dir / name, target / name)
        (target / 'VERSION').write_text(bridge.bridge_version() + "\n", encoding='utf-8')
        env = dict(os.environ, PROJECT_BRIDGE_ROOT=str(self.root), PROJECT_BRIDGE_AGENT='codex')
        process = subprocess.Popen([sys.executable, str(target / 'server.py')], env=env,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        def rpc(request):
            process.stdin.write(json.dumps(request) + '\n')
            process.stdin.flush()
            return json.loads(process.stdout.readline())
        try:
            rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'codex', 'version': 'fixture'}}})
            call = {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'project_status'}}
            self.assertFalse(rpc(call)['result']['isError'])
            old_digest = bridge.adapter_config_hash(self.root, 'codex')
            with (target / 'server.py').open('a') as output:
                output.write('\n# changed while MCP remains alive\n')
            self.assertNotEqual(old_digest, bridge.adapter_config_hash(self.root, 'codex'))
            self.assertFalse(rpc(call)['result']['isError'])
            conn = bridge.connect(self.root)
            try:
                hashes = [r[0] for r in conn.execute('SELECT config_hash FROM adapter_observations')]
            finally:
                conn.close()
            self.assertEqual(hashes, [old_digest, old_digest])
        finally:
            process.communicate(timeout=10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
