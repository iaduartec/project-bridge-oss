#!/usr/bin/env python3
"""Evidence-based doctor; presence, loading and successful operation are separate."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import threading

try:
    from . import bridge  # package mode
except ImportError:  # kit-copy mode
    import bridge  # noqa: E402


def command_handlers_valid(handlers):
    """Validate supported handlers without executing arbitrary hook commands."""
    if not isinstance(handlers, list) or not handlers:
        return False
    for handler in handlers:
        if not isinstance(handler, dict) or handler.get('type') != 'command':
            return False
        command = handler.get('command')
        if not isinstance(command, str) or not command.strip():
            return False
        if shutil.which('sh') is None:
            # No POSIX shell to syntax-check against (e.g. native Windows,
            # where Codex runs commandWindows instead): shape checks above
            # already passed; do not fail the configuration for this.
            continue
        try:
            result = subprocess.run(['sh', '-n'], input=command, text=True,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return False
        if result.returncode:
            return False
    return True


def codex_event_valid(groups):
    if not (isinstance(groups, list) and bool(groups)):
        return False
    for group in groups:
        if not isinstance(group, dict):
            return False
        matcher = group.get('matcher')
        if matcher is not None:
            if not isinstance(matcher, str):
                return False
            try:
                re.compile(matcher)
            except re.error:
                return False
        if not command_handlers_valid(group.get('hooks')):
            return False
    return True


def install_consistency_warning(root, mcp):
    """Flag a bare-name MCP command whose PATH resolution is a different
    Bridge installation than the selected one (receipts still binding the
    version are the hard gate; this explains the divergence early)."""
    command = mcp.get('command') if isinstance(mcp, dict) else None
    if isinstance(command, list):
        if not command:
            return None
        exe = command[0]
    elif isinstance(command, str):
        exe = command
    else:
        return None
    if not isinstance(exe, str) or '/' in exe or '\\' in exe:
        return None  # absolute/pinned commands are version-bound by receipts
    resolved = shutil.which(exe)
    if not resolved:
        return None
    _rc, out = run(root, [resolved, 'version'])
    match = re.search(r'Project Bridge (\S+)', out or '')
    if not match:
        return None
    found, selected = match.group(1), bridge.bridge_version()
    if found == selected:
        return None
    return (f'PATH resolves {exe} ({resolved}) as Project Bridge {found}, but this doctor is '
            f'{selected}; align PATH or re-run bridge init with the intended installation so '
            'MCP, hooks/plugins and receipts share one Bridge version')


def run(root, argv, timeout=15):
    try:
        p = subprocess.run(argv, cwd=root, capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, PWD=str(Path(root).resolve())))
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def probe_mcp(root, agent, mcp):
    """Backend check, explicitly labelled; never certifies client execution."""
    root = Path(root).resolve()
    command = mcp.get('command')
    if isinstance(command, str):
        command = [command] + mcp.get('args', [])
    if not isinstance(command, list) or not command:
        return False
    env = dict(os.environ)
    env.update(mcp.get('env', mcp.get('environment', {})))
    env.update(PROJECT_BRIDGE_ROOT=str(root), PROJECT_BRIDGE_AGENT=agent,
               PROJECT_BRIDGE_PROBE='1', PWD=str(Path(root).resolve()))
    try:
        process = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return False
    timer = threading.Timer(8, process.kill)
    timer.start()
    try:
        requests = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'doctor-backend-probe', 'version': '1'}}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'project_status', 'arguments': {}}},
        ]
        out, _ = process.communicate('\n'.join(json.dumps(r) for r in requests) + '\n')
        responses = {r['id']: r for r in (json.loads(line) for line in out.splitlines()) if 'id' in r}
        payload = responses[3]['result']
        state = json.loads(payload['content'][0]['text'])
        return (process.returncode == 0 and not payload.get('isError')
                and responses[1]['result']['serverInfo']['name'] == 'project-bridge'
                and any(t['name'] == 'claim_task' for t in responses[2]['result']['tools'])
                and Path(state['root']).resolve() == root
                and state.get('project_id') == bridge.load_config(root)['project_id'])
    except (ValueError, KeyError, TypeError, OSError):
        return False
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
        process.wait()


def check(root, live=True):
    root = Path(root).resolve()
    checks = []

    def add(status, component, detail):
        checks.append(dict(status=status, component=component, detail=detail))

    try:
        raw = json.loads((root / '.agents/config/bridge.json').read_text())
        cfg = bridge.load_config(root)
        if not raw.get('project', {}).get('id'):
            add('WARN', 'project.identity', 'legacy identity; set project.id before copying to another machine')
        else:
            add('PASS', 'project.identity', cfg.get('project_id', raw['project']['id']))
        conn = bridge.connect(root)
        integrity = conn.execute('PRAGMA quick_check').fetchone()[0]
        if integrity != 'ok':
            raise RuntimeError('integrity')
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS doctor_probe (value INTEGER)')
        conn.execute('INSERT INTO doctor_probe VALUES (1)')
        conn.rollback()
        # Timestamps have second precision; the last inserted receipt wins ties.
        observations = conn.execute('SELECT * FROM adapter_observations ORDER BY observed_at DESC, id DESC').fetchall()
        conn.close()
        add('PASS', 'storage', f'SQLite integrity, write+rollback; schema {bridge.SCHEMA_VERSION}')
    except Exception as exc:
        add('FAIL', 'storage/config', f'{type(exc).__name__}; no client can be certified')
        return checks
    if run(root, ['git', 'rev-parse', '--show-toplevel'])[0]:
        add('FAIL', 'git', 'repository unavailable')
    else:
        add('PASS', 'git', 'repository accessible')
    if run(root, ['git', 'check-ignore', '-q', '.agents/state/project-bridge.sqlite'])[0]:
        add('FAIL', 'storage.ignore', 'coordination state is tracked or not ignored')
    for agent in ('codex', 'opencode', 'agy', 'claude-code', 'gemini-cli'):
        if agent in cfg['disabled_agents']:
            add('PASS', f'{agent}.enabled', 'disabled by project config; not checked')
            continue
        binary = bridge.AGENT_BINARIES.get(agent, agent)
        version_rc, version = run(root, [binary, '--version']) if live else (1, '')
        if not version.strip():
            version_rc = 1
        add('WARN' if version_rc else 'PASS', f'{agent}.executable',
            ('no version reported' if live else 'skipped (--offline)') if version_rc else version.strip().splitlines()[0][:100])
        try:
            if agent == 'codex':
                data = tomllib.loads((root / '.codex/config.toml').read_text())
                mcp = data['mcp_servers']['project-bridge']
                hooks = json.loads((root / '.codex/hooks.json').read_text())['hooks']
                valid = (mcp.get('enabled', True)
                         and all(codex_event_valid(hooks.get(e)) for e in ('SessionStart', 'Stop'))
                         and ('SessionEnd' not in hooks or codex_event_valid(hooks.get('SessionEnd'))))
            elif agent == 'opencode':
                mcp = json.loads((root / 'opencode.json').read_text())['mcp']['servers']['project-bridge']
                # OpenCode precedence: a same-named server in the local
                # .opencode/opencode.json (gitignored, package mode) replaces
                # the shared entry entirely. Probe what OpenCode would run.
                local_path = root / '.opencode/opencode.json'
                if local_path.is_file():
                    local = json.loads(local_path.read_text())
                    local_mcp = local.get('mcp') if isinstance(local, dict) else None
                    local_servers = local_mcp.get('servers') if isinstance(local_mcp, dict) else None
                    entry = local_servers.get('project-bridge') if isinstance(local_servers, dict) else None
                    if entry is not None:
                        mcp = entry
                valid = mcp.get('enabled', True) and (root / '.opencode/plugins/project-bridge.ts').is_file()
            elif agent == 'claude-code':
                mcp = json.loads((root / '.mcp.json').read_text())['mcpServers']['project-bridge']
                valid = not mcp.get('disabled', False)
            elif agent == 'gemini-cli':
                mcp = json.loads((root / '.gemini/settings.json').read_text())['mcpServers']['project-bridge']
                valid = not mcp.get('disabled', False)
            else:
                mcp = json.loads((root / '.agents/mcp_config.json').read_text())['mcpServers']['project-bridge']
                hooks = json.loads((root / '.agents/hooks.json').read_text())
                valid = not mcp.get('disabled', False) and all(
                    any(isinstance(v, dict) and v.get('enabled', True) and command_handlers_valid(v.get(event)) for v in hooks.values())
                    for event in ('PreInvocation', 'Stop'))
            if not valid:
                add('FAIL', f'{agent}.configuration', 'adapter disabled/incomplete')
                continue
            # This is intentionally not a runtime PASS.
            add('UNVERIFIED', f'{agent}.configuration', 'syntax valid; runtime checks below')
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            add('FAIL', f'{agent}.configuration', 'missing/invalid configuration for installed client')
            continue
        if live:
            healthy = probe_mcp(root, agent, mcp)
            add('PASS' if healthy else 'FAIL', f'{agent}.mcp.backend',
                'configured command: initialize/list/project_status (backend probe, not client)' if healthy else 'configured command cannot operate against this project')
            divergence = install_consistency_warning(root, mcp)
            if divergence:
                add('WARN', f'{agent}.install-consistency', divergence)
        if live and not version_rc:
            if agent == 'codex':
                rc, out = run(root, ['codex', 'mcp', 'get', 'project-bridge', '--json'])
                try:
                    discovered = json.loads(out)
                    transport = discovered['transport']
                    recognized = (not rc and discovered.get('name') == 'project-bridge'
                                  and discovered.get('enabled') is True
                                  and transport.get('type') == 'stdio'
                                  and transport.get('command') == mcp.get('command')
                                  and transport.get('args', []) == mcp.get('args', [])
                                  and all(transport.get('env', {}).get(k) == v for k, v in mcp.get('env', {}).items()))
                except (ValueError, KeyError, TypeError, AttributeError):
                    recognized = False
                add('UNVERIFIED' if recognized else 'FAIL', 'codex.discovery',
                    'CLI recognizes configuration; operation still requires tool call' if recognized else 'CLI does not recognize enabled MCP')
            elif agent == 'opencode':
                if not version.strip().startswith('opencode v2.'):
                    add('FAIL', 'opencode.compatibility', 'V2 adapter requires a supported V2 client')
                for endpoint in ('mcp', 'plugin'):
                    rc, out = run(root, ['opencode', 'api', 'GET', '/api/' + endpoint,
                                         '-H', 'x-opencode-directory:' + str(root)])
                    try:
                        data = json.loads(out)
                        located = Path(data['location']['directory']).resolve() == root
                        if endpoint == 'mcp':
                            entries = [e for e in data['data'] if e.get('name') == 'project-bridge']
                            active = any(e['status']['status'] == 'connected' for e in entries)
                        else:
                            entries = [e for e in data['data'] if e.get('source', {}).get('path') == str(root / '.opencode/plugins/project-bridge.ts')]
                            active = any(e['state']['status'] == 'active' for e in entries)
                        add('PASS' if not rc and located and active else 'FAIL', f'opencode.{endpoint}.loaded',
                            'exact project loaded in daemon' if located and active else 'missing/inactive/wrong project in daemon')
                        if endpoint == 'plugin' and located:
                            extra = [e for e in data['data']
                                     if str(e.get('id', '')).startswith('project-bridge')
                                     and e.get('state', {}).get('status') == 'active'
                                     and e.get('source', {}).get('path') != str(root / '.opencode/plugins/project-bridge.ts')]
                            if extra:
                                add('WARN', 'opencode.plugin.duplicates',
                                    'additional active Bridge plugin; ancestor/global callbacks may duplicate lifecycle work')
                    except (ValueError, KeyError, TypeError):
                        add('FAIL', f'opencode.{endpoint}.loaded', 'runtime response unavailable/incompatible')
            elif agent == 'claude-code':
                rc, out = run(root, [binary, 'mcp', 'get', 'project-bridge'])
                add('UNVERIFIED' if not rc else 'FAIL', 'claude-code.discovery',
                    'CLI recognizes configuration; operation still requires tool call' if not rc else 'CLI does not recognize enabled MCP')
            elif agent == 'gemini-cli':
                add('UNVERIFIED', 'gemini-cli.discovery', 'require real project tool call; backend probe above is not client evidence')
            else:
                add('UNVERIFIED', 'agy.discovery', 'global mcp list does not certify workspace; require real project tool call')
        digest = bridge.adapter_config_hash(root, agent)
        # OpenCode's `plugin` receipt records plugin *loading* (see the daemon
        # check above); only a real idle/cli_stop closure certifies operation.
        required = {'codex': ['mcp', 'start', 'stop'], 'opencode': ['mcp', 'idle'],
                    'agy': ['mcp', 'preinvocation', 'stop'],
                    'claude-code': ['mcp'], 'gemini-cli': ['mcp']}[agent]
        for component in required:
            alternatives = {component, 'cli_stop'} if agent == 'opencode' and component == 'idle' else {component}
            rows = [r for r in observations if r['agent'] == agent and r['component'] in alternatives]
            current = False
            if rows and live and not version_rc:
                row = rows[0]
                try:
                    stamp = datetime.datetime.fromisoformat(row['observed_at'].replace('Z', '+00:00'))
                    age = (datetime.datetime.now(datetime.timezone.utc) - stamp).total_seconds()
                    evidence = json.loads(row['detail'])
                    current = (0 <= age <= 86400 and row['config_hash'] == digest
                               and row['bridge_version'] == bridge.bridge_version()
                               and evidence.get('client_version') == version.strip())
                    if component == 'mcp':
                        name = evidence.get('client_name', '').lower()
                        current = current and bool(name) and not any(s in name for s in ('test', 'probe', 'harness'))
                except (ValueError, KeyError):
                    pass
            label = 'closure' if agent == 'opencode' and component == 'idle' else component
            add('PASS' if current else 'UNVERIFIED', f'{agent}.{label}.operation',
                'successful invocation observed with current adapter (<=24h)' if current else 'no fresh successful invocation; run isolated real-client test')
        observed = [c for c in checks if c['component'].startswith(agent + '.') and c['component'].endswith('.operation')]
        failed = any(c['status'] == 'FAIL' for c in checks if c['component'].startswith(agent + '.'))
        if observed and all(c['status'] == 'PASS' for c in observed) and not failed:
            for c in checks:
                if c['component'] in {agent + '.configuration', agent + '.discovery'}:
                    c.update(status='PASS', detail='configuration used by successful current client operations')
    return checks


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--json', action='store_true')
    p.add_argument("--offline", action="store_true", help="Skip client and configured MCP commands. Use live checks only in trusted projects.")
    p.add_argument('--strict', action='store_true', help='exit 2 when operation evidence is pending')
    args = p.parse_args()
    checks = check(bridge.repo_root().resolve(), live=not args.offline)
    counts = {s: sum(c['status'] == s for c in checks) for s in ('PASS', 'FAIL', 'WARN', 'UNVERIFIED')}
    if args.json:
        print(json.dumps({'checks': checks, 'counts': counts}, indent=2))
    else:
        for c in checks:
            print(f"{c['status']:<10} {c['component']}: {c['detail']}")
        print('doctor: ' + ', '.join(f'{k}={v}' for k,v in counts.items()))
    return 1 if counts['FAIL'] else 2 if args.strict and counts['UNVERIFIED'] else 0


if __name__ == '__main__':
    sys.exit(main())
