import datetime
import json
import re
import shlex
from pathlib import Path
from . import backup, core, staging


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
    if (core.HOME / '.gentle-shell').exists() and 'codex' not in detected:
        detected.append('codex')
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
        if entry.get('state') == 'incomplete':
            results.append({'id': ident, 'status': 'failed: incomplete installation', 'note': note})
            failed = True
            continue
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
        cmd = core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['add', '<staged checkout>', '--skill', dep['skill'], '-g', '-y', '-a'] + agents
        if args.dry_run:
            results.append({'id': ident, 'status': 'planned: ' + shlex.join(cmd), 'note': note})
            continue
        remote = core.run(core.command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
        head = remote.stdout.split()[0] if remote and not remote.returncode and remote.stdout.split() else None
        commit = dep.get('reviewed_commit')
        if head and head != commit:
            note = 'newer upstream available; review required before update'
        try:
            old_lock = backup.read_lock()['skills'].get(dep['skill'])
        except ValueError:
            results.append({'id': ident, 'status': 'failed: invalid skills lock', 'note': note})
            failed = True
            continue
        canonical = core.HOME / '.agents/skills' / dep['skill']
        destinations = list(dict.fromkeys([canonical] + [Path(core.expand(directory)) / dep['skill'] for agent in agents
                        for directory in manifest['agent_discovery'].get(agent, [])]))
        preexisting = {path for path in destinations if path.exists() or backup.is_link(path)}
        if preexisting:
            results.append({'id': ident, 'status': 'failed: install destination already exists', 'note': note})
            failed = True
            continue
        started = False
        launch_existing = set()
        staged_hash = None
        state_write_started = False
        previous_record = state['deps'].get(ident)
        try:
            if any(backup.redirected_root(path.parent) for path in destinations):
                raise ValueError('linked discovery root; manual action required')
            with staging.stage(dep, commit) as (repo, _, staged_hash):
                cmd[cmd.index('<staged checkout>')] = str(repo)
                if any(backup.redirected_root(path.parent) for path in destinations):
                    raise ValueError('linked discovery root; manual action required')
                launch_existing = {path for path in destinations if path.exists() or backup.is_link(path)}
                if launch_existing:
                    raise ValueError('install destination already exists')
                started = True
                result = core.run(cmd, timeout=180, telemetry=True)
                found = {agent: [Path(core.expand(directory)) / dep['skill']
                                 for directory in manifest['agent_discovery'].get(agent, [])
                                 if verify(Path(core.expand(directory)) / dep['skill'], dep['skill'])]
                         for agent in agents}
                paths = list(dict.fromkeys(p for values in found.values() for p in values))
                allowed_roots = {Path(core.expand(directory)).resolve() for dirs in manifest['agent_discovery'].values() for directory in dirs}
                for path in list(paths):
                    if backup.is_link(path):
                        if (canonical.parent.resolve() not in allowed_roots or backup.is_link(canonical)
                                or not canonical.is_dir() or path.resolve() != canonical.resolve()):
                            raise ValueError('linked skill target is not the authorized canonical directory')
                        if canonical not in paths:
                            paths.append(canonical)
                if not result or result.returncode or not all(found.values()) or not paths:
                    raise ValueError('skills install or verification failed')
                if any(core.folder_hash(path) != staged_hash for path in paths):
                    raise ValueError('installed content does not match staged skill')
                backup.write_lock_entry(dep['skill'], None, defaults_only=True)
                state['deps'][ident] = {'source': dep['source'], 'installed_commit': commit, 'commit': commit,
                                        'installed_hash': staged_hash, 'installed_at': now(), 'paths': list(map(str, paths)),
                                        'agents': agents}
                state_write_started = True
                core.atomic_write(core.STATE / 'state.json', state)
            status = 'installed'
        except (OSError, ValueError, KeyError) as error:
            if previous_record is None:
                state['deps'].pop(ident, None)
            else:
                state['deps'][ident] = previous_record
            status = 'failed: ' + str(error)
            failed = True
            if state_write_started:
                try:
                    core.atomic_write(core.STATE / 'state.json', state)
                except (OSError, ValueError) as state_error:
                    status += '; state revert failed: ' + str(state_error)
            if started:
                try:
                    for path in destinations:
                        if path not in launch_existing and path != canonical and backup.is_link(path) and path.resolve() == canonical.resolve():
                            backup.remove(path)
                    if (canonical not in launch_existing and not backup.is_link(canonical) and canonical.is_dir()
                            and core.folder_hash(canonical) == staged_hash):
                        backup.remove(canonical)
                    backup.write_lock_entry(dep['skill'], old_lock)
                except (OSError, ValueError) as cleanup_error:
                    status += '; cleanup failed: ' + str(cleanup_error)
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
