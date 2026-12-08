import datetime
import json
import re
import shlex
from pathlib import Path
from . import core


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def log(action):
    path = core.STATE / 'logs/actions.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(timestamp=now(), **action)) + '\n')


def verify(path, name):
    try:
        text = (path / 'SKILL.md').read_text(encoding='utf-8')
        match = re.match(r'^---\s*\n(.*?)\n---(?:\s|$)', text, re.S)
        return bool(match and re.search(r'^name:\s*[\'"]?' + re.escape(name) + r'[\'"]?\s*$', match.group(1), re.M))
    except (OSError, UnicodeError):
        return False


def install(manifest, args):
    entries = core.inventory(manifest, args.project)
    detected = [a for a, p in [('codex', '.codex'), ('claude-code', '.claude'), ('pi', '.pi')] if (core.HOME / p).exists()]
    results = []
    failed = False
    state = core.load(core.STATE / 'state.json', {})
    state.setdefault('deps', {})
    shared = False
    known = {d['id'] for d in manifest['dependencies']}
    unknown = set(args.include) - known
    if unknown:
        return {'error': 'unknown dependency: ' + ', '.join(sorted(unknown))}, 2
    for dep, entry in zip(manifest['dependencies'], entries):
        ident = dep['id']
        if dep.get('requires_authorization') and ident not in args.include:
            continue
        if dep['priority'] != 'base' and ident not in args.include:
            continue
        if dep['owner'] == 'rtb-financial-ui-audit':
            if entry['state'] in ('shared-audit', 'not-configured', 'per-project (no --project)'):
                shared = True
            continue
        if dep['owner'] != 'rtb-financial-ui-design' or dep['install_method'] != 'skills-cli':
            results.append({'id': ident, 'status': 'report-only'})
            continue
        note = 'authorization required' if dep.get('requires_authorization') else None
        if entry['paths']:
            results.append({'id': ident, 'status': 'already installed', 'note': note})
            continue
        if args.offline:
            results.append({'id': ident, 'status': 'skipped: offline', 'note': note})
            continue
        agents = [a for a in detected if a in dep.get('agents', [])]
        if not agents:
            results.append({'id': ident, 'status': 'failed: no supported agents detected', 'note': note})
            failed = True
            continue
        cmd = core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['add', dep['source'], '--skill', dep['skill'], '-g', '-y', '-a'] + agents
        if args.dry_run:
            results.append({'id': ident, 'status': 'planned: ' + shlex.join(cmd), 'note': note})
            continue
        result = core.run(cmd, timeout=180, telemetry=True)
        paths = list(dict.fromkeys(str(Path(core.expand(directory)) / dep['skill'])
                                   for agent in agents
                                   for directory in manifest['agent_discovery'].get(agent, [])
                                   if Path(core.expand(directory)).is_dir()))
        if not result or result.returncode or not paths or not all(verify(Path(p), dep['skill']) for p in paths):
            status = 'failed: skills install or verification failed'
            failed = True
        else:
            lock = core.load(core.HOME / '.agents/.skill-lock.json', {}).get('skills', {}).get(dep['skill'], {})
            commit = lock.get('commit')
            if not commit:
                remote = core.run(core.command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
                commit = remote.stdout.split()[0] if remote and not remote.returncode and remote.stdout.split() else None
            state['deps'][ident] = {'installed_hash': core.folder_hash(Path(paths[0])), 'commit': commit, 'installed_at': now(), 'paths': paths}
            core.atomic_write(core.STATE / 'state.json', state)
            status = 'installed'
        item = {'id': ident, 'status': status, 'note': note}
        results.append(item)
        log(item)
    if shared:
        audit = core.audit_command()
        if not audit:
            delegated = 'delegated: rtb-financial-ui-audit not available; run its installer'
        elif args.dry_run:
            delegated = 'planned: ' + shlex.join(audit + ['update', '--json', '--dry-run'] + (['--offline'] if args.offline else []))
        else:
            result = core.run(audit + ['update', '--json'] + (['--offline'] if args.offline else []), timeout=180)
            if not result or result.returncode:
                delegated = 'delegated: audit update failed'
                failed = True
            else:
                try:
                    delegated = json.loads(result.stdout.lstrip('\ufeff'))
                except ValueError:
                    delegated = 'delegated: invalid audit response'
                    failed = True
            log({'id': 'audit', 'status': delegated})
        results.append({'id': 'audit', 'status': delegated})
    return {'actions': results}, int(failed)
