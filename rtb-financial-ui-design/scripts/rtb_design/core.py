import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get('RTB_UI_DESIGN_USER_HOME', str(Path.home())))
STATE = Path(os.environ.get('RTB_UI_DESIGN_HOME', str(HOME / '.rtb-financial-ui-design')))
MANIFEST = Path(os.environ.get('RTB_UI_DESIGN_MANIFEST', str(PACKAGE / 'config/dependencies.json')))


def load(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def expand(path):
    if path.startswith('~'):
        path = str(HOME) + path[1:]
    return os.path.expandvars(path)


def command(var, default):
    return shlex.split(os.environ.get(var, default), posix=True)


def resolve_command(args):
    if not args:
        return args
    return [shutil.which(args[0]) or args[0], *args[1:]]


def run(args, timeout=20, telemetry=False):
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    if telemetry:
        env.update(DISABLE_TELEMETRY='1', DO_NOT_TRACK='1')
    try:
        return subprocess.run(resolve_command(args), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None


def folder_hash(path):
    digest = hashlib.sha256()
    for item in sorted(path.rglob('*')):
        rel = item.relative_to(path)
        if any(part in ('.git', '__pycache__') for part in rel.parts) or not item.is_file():
            continue
        digest.update(rel.as_posix().encode())
        digest.update(b'\0')
        digest.update(item.read_bytes())
        digest.update(b'\0')
    return digest.hexdigest()


def configured_servers():
    servers = set()
    for relative in ('.gentle-shell/agent/mcp.json', '.pi/agent/mcp.json', '.claude.json'):
        data = load(HOME / relative, {})
        if isinstance(data, dict):
            for key in ('mcpServers', 'servers'):
                group = data.get(key, {})
                if isinstance(group, dict):
                    servers.update(group)
    try:
        import tomllib
        with (HOME / '.codex/config.toml').open('rb') as f:
            data = tomllib.load(f)
        servers.update(data.get('mcp_servers', {}))
    except (OSError, ValueError, ImportError):
        pass
    return {s.lower().replace('_', '-') for s in servers}


def inventory(manifest, project=None):
    lock = load(HOME / '.agents/.skill-lock.json', {}).get('skills', {})
    saved = load(STATE / 'state.json', {}).get('deps', {})
    results = []
    servers = configured_servers()
    for dep in manifest['dependencies']:
        matrix = {}
        paths = []
        for agent, dirs in manifest['agent_discovery'].items():
            found = [str(Path(expand(d)) / dep['skill']) for d in dirs if (Path(expand(d)) / dep['skill']).is_dir()]
            matrix[agent] = found
            paths.extend(found)
        stores = []
        for pattern in dep.get('candidate_globs', []):
            stores.extend(p for p in glob.glob(expand(pattern)) if Path(p).is_dir())
        stores = list(dict.fromkeys(stores))
        def store_version(path):
            parts = Path(path).parts
            try:
                value = parts[parts.index('gentle-pi') + 1]
                match = re.match(r'^(\d+)\.(\d+)\.(\d+)', value)
                return (tuple(map(int, match.groups())) if match else (0, 0, 0), Path(path).stat().st_mtime)
            except (ValueError, IndexError, OSError):
                return ((0, 0, 0), 0)
        active = max(stores, key=store_version) if stores else None
        if active:
            paths.append(active)
        owner = dep['owner']
        present = bool(paths)
        baseline = saved.get(dep['id'], {}).get('installed_hash')
        modified = present and baseline and folder_hash(Path(paths[0])) != baseline
        state = ('locally-modified' if modified else 'gentle-managed' if present and owner == 'gentle-shell'
                 else 'installed' if present else 'optional-absent' if dep['priority'] == 'optional'
                 else 'shared-audit' if owner == 'rtb-financial-ui-audit' else 'missing')
        entry = lock.get(dep['skill'], {})
        record = dict(id=dep['id'], state=state, owner=owner, trust=dep['trust'],
                      agents=matrix, paths=paths, baseline='recorded' if baseline else 'unknown-baseline',
                      installed=entry)
        if owner == 'gentle-shell':
            record.update(active_path=active, version='.'.join(map(str, store_version(active)[0])) if active else None,
                          stale_copies=max(0, len(stores) - 1))
        if dep['id'] == 'axe-core':
            record['state'] = 'per-project' if project else 'per-project (no --project)'
            if project:
                root = Path(project)
                package = load(root / 'package.json', {})
                record['project_present'] = any('@axe-core/playwright' in package.get(key, {}) for key in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies')) or (root / 'node_modules/@axe-core/playwright').is_dir()
        elif dep['type'] in ('mcp', 'npm'):
            aliases = {'playwright': {'playwright', 'playwright-mcp'},
                       'chrome-devtools-mcp': {'chrome-devtools', 'chrome-devtools-mcp'},
                       'axe-core': {'axe-core', '@axe-core/playwright'}}
            record['configuration'] = 'configured' if servers.intersection(aliases.get(dep['id'], {dep['id']})) else 'not-configured'
            if owner == 'rtb-financial-ui-audit':
                record['state'] = record['configuration']
        results.append(record)
    return results


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            name = f.name
            json.dump(data, f, indent=2)
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def audit_command():
    if 'RTB_UI_DESIGN_AUDIT_CMD' in os.environ:
        return command('RTB_UI_DESIGN_AUDIT_CMD', '')
    path = shutil.which('rtb-ui-update')
    return [path] if path else []


def audit_check(audit, offline, max_age):
    if not audit:
        return None, 'delegated: rtb-financial-ui-audit not available', None
    args = resolve_command(audit) + ['check', '--json', '--max-age', str(max_age)]
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    reason = None
    try:
        try:
            result = subprocess.run(args + (['--offline'] if offline else []), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180, env=env)
        except subprocess.TimeoutExpired:
            if offline:
                return None, 'audit CLI failed: timed out', None
            reason = 'audit online check timed out'
            result = subprocess.run(args + ['--offline'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180, env=env)
        if result.returncode:
            return None, f'audit CLI failed: exit {result.returncode}', reason
        data = json.loads(result.stdout.lstrip('\ufeff'))
        if not isinstance(data, dict) or not isinstance(data.get('deps'), list):
            return None, 'audit CLI failed: invalid response', reason
        return data, None, reason
    except subprocess.TimeoutExpired:
        return None, 'audit CLI failed: timed out', reason
    except OSError:
        return None, 'audit CLI failed: could not execute', reason
    except ValueError:
        return None, 'audit CLI failed: invalid JSON', reason


def check(manifest, entries, offline, max_age):
    cache = load(STATE / 'checks.json', {})
    dirty = False
    delegated, audit_error, audit_reason = audit_check(audit_command(), offline, max_age)
    for dep, entry in zip(manifest['dependencies'], entries):
        owner = dep['owner']
        if owner == 'gentle-shell':
            entry['update_status'] = 'managed by Gentle Shell (gentle-pi); update via Gentle Shell'
        elif owner == 'rtb-financial-ui-audit':
            items = delegated.get('deps', []) if delegated else []
            match = next((x for x in items if x.get('name') in (dep['id'], dep['name'])), {})
            entry['update_status'] = match.get('update_status', audit_error or 'delegated: not tracked by audit check')
            if audit_reason:
                entry['reason'] = audit_reason
        elif owner == 'rtb-financial-ui-design':
            old = cache.get(dep['id'], {})
            fresh = time.time() - old.get('timestamp', 0) < max_age * 60
            reason = None
            if offline:
                reason = 'offline'
            elif not fresh:
                result = run(command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
                if result and result.returncode == 0 and result.stdout.split():
                    old = {'timestamp': time.time(), 'commit': result.stdout.split()[0]}
                    cache[dep['id']] = old
                    dirty = True
                else:
                    reason = 'unreachable'
            installed = entry['installed'].get('commit') or load(STATE / 'state.json', {}).get('deps', {}).get(dep['id'], {}).get('commit')
            entry['update_status'] = ('up-to-date' if installed == old.get('commit') else 'outdated') if installed and old.get('commit') else 'unknown'
            if entry['state'] == 'missing' and old.get('commit'):
                entry['update_status'] = 'not installed; latest ' + old['commit'][:7]
            entry['available_commit'] = old.get('commit')
            if reason:
                entry['reason'] = reason
        else:
            entry['update_status'] = 'report-only'
    if dirty:
        atomic_write(STATE / 'checks.json', cache)
    return entries
