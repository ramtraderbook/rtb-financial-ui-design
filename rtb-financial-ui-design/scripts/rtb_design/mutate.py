import datetime
import json
import re
import shlex
from pathlib import Path
from . import backup, core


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
            if dep['priority'] == 'base' and (entry['state'] in ('shared-audit', 'not-configured') or (dep['type'] == 'npm' and args.project and not entry.get('project_present'))):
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
        remote = core.run(core.command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
        commit = remote.stdout.split()[0] if remote and not remote.returncode and remote.stdout.split() else None
        if not commit:
            results.append({'id': ident, 'status': 'failed: unable to verify upstream revision', 'note': note})
            failed = True
            continue
        if commit != dep.get('reviewed_commit'):
            if not args.accept_unreviewed:
                results.append({'id': ident, 'status': 'failed: upstream changed since review; review required', 'note': note})
                failed = True
                continue
            note = 'authorized unreviewed upstream revision'
        try:
            old_lock = backup.read_lock()['skills'].get(dep['skill'])
        except ValueError:
            results.append({'id': ident, 'status': 'failed: invalid skills lock', 'note': note})
            failed = True
            continue
        destinations = [Path(core.expand(directory)) / dep['skill'] for agent in agents
                        for directory in manifest['agent_discovery'].get(agent, [])]
        if any(path.exists() or backup.is_link(path) for path in destinations):
            results.append({'id': ident, 'status': 'failed: install destination already exists', 'note': note})
            failed = True
            continue
        result = core.run(cmd, timeout=180, telemetry=True)
        remote_after = core.run(core.command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
        after = remote_after.stdout.split()[0] if remote_after and not remote_after.returncode and remote_after.stdout.split() else None
        if after != commit:
            try:
                for path in destinations:
                    backup.remove(path)
                lock = backup.read_lock()
                if old_lock is None:
                    lock['skills'].pop(dep['skill'], None)
                else:
                    lock['skills'][dep['skill']] = old_lock
                lock_path = core.HOME / '.agents/.skill-lock.json'
                if lock_path.exists() or old_lock is not None:
                    core.atomic_write(lock_path, lock)
                status = 'failed: upstream changed during install; installation removed'
            except (OSError, ValueError) as error:
                status = 'failed: upstream changed during install; cleanup failed: ' + str(error)
            results.append({'id': ident, 'status': status, 'note': note})
            failed = True
            continue
        found = {agent: [str(Path(core.expand(directory)) / dep['skill'])
                         for directory in manifest['agent_discovery'].get(agent, [])
                         if verify(Path(core.expand(directory)) / dep['skill'], dep['skill'])]
                 for agent in agents}
        paths = list(dict.fromkeys(p for values in found.values() for p in values))
        if not result or result.returncode or not all(found.values()):
            status = 'failed: skills install or verification failed'
            failed = True
        else:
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
            delegated = 'planned: ' + shlex.join(audit + ['update', '--json', '--dry-run'] + (['--offline'] if args.offline else []) + (['--project', args.project] if args.project else []))
        else:
            result = core.run(audit + ['update', '--json'] + (['--offline'] if args.offline else []) + (['--project', args.project] if args.project else []), timeout=180)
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
