import json
import time
from pathlib import Path
from . import backup, core, mutate, staging


def delegate(args):
    audit = core.audit_command()
    if not audit:
        return 'delegated: rtb-financial-ui-audit not available; run its installer', False
    cmd = audit + ['update', '--json'] + (['--dry-run'] if args.dry_run else []) + (['--offline'] if args.offline else []) + (['--project', args.project] if args.project else [])
    result = core.run(cmd, timeout=180)
    if not result or result.returncode:
        return 'delegated: audit update failed', True
    try:
        return json.loads(result.stdout.lstrip('\ufeff')), False
    except ValueError:
        return 'delegated: invalid audit response', True


def update(manifest, args):
    deps = manifest['dependencies']
    known = {d['id'] for d in deps}
    unknown = set(args.ids) - known
    if unknown:
        return {'error': 'unknown dependency: ' + ', '.join(sorted(unknown))}, 2
    entries = core.inventory(manifest, args.project)
    state = core.load(core.STATE / 'state.json', {})
    records = state.setdefault('deps', {})
    cache = core.load(core.STATE / 'checks.json', {})
    actions = []
    failed = False
    shared = False
    for dep, entry in zip(deps, entries):
        ident = dep['id']
        if args.ids and ident not in args.ids:
            continue
        if dep['owner'] == 'rtb-financial-ui-audit':
            if args.ids:
                actions.append({'id': ident, 'status': 'shared dependency owned by rtb-financial-ui-audit; run: rtb-ui-update update'})
            else:
                shared = True
            continue
        if dep['owner'] != 'rtb-financial-ui-design' or dep['install_method'] != 'skills-cli':
            actions.append({'id': ident, 'status': 'report-only'})
            continue
        record = records.get(ident)
        if not entry['paths']:
            actions.append({'id': ident, 'status': 'not installed'})
            continue
        if args.offline:
            actions.append({'id': ident, 'status': 'skipped: offline'})
            continue
        previous = cache.get(ident, {})
        if time.time() - previous.get('timestamp', 0) >= args.max_age * 60:
            result = core.run(core.command('RTB_UI_DESIGN_GIT_CMD', 'git') + ['ls-remote', 'https://github.com/' + dep['source'], 'HEAD'])
            if not result or result.returncode or not result.stdout.split():
                actions.append({'id': ident, 'status': 'skipped: unreachable'})
                continue
            previous = {'timestamp': time.time(), 'commit': result.stdout.split()[0]}
            cache[ident] = previous
            if not args.dry_run:
                core.atomic_write(core.STATE / 'checks.json', cache)
        installed = (record or {}).get('installed_commit') or (record or {}).get('commit') or entry['installed'].get('commit')
        if not installed or not record or not record.get('installed_hash'):
            actions.append({'id': ident, 'status': 'failed: unknown installation baseline'})
            failed = True
            continue
        if str(record.get('source', '')).lower().removesuffix('.git').rstrip('/') != dep['source'].lower().removesuffix('.git').rstrip('/'):
            actions.append({'id': ident, 'status': 'failed: source mismatch'})
            failed = True
            continue
        if installed == previous.get('commit'):
            actions.append({'id': ident, 'status': 'up-to-date'})
            continue
        paths = list(dict.fromkeys(record.get('paths', [])))
        if not paths or any(not Path(p).is_dir() for p in paths):
            actions.append({'id': ident, 'status': 'failed: installed path missing'})
            failed = True
            continue
        if any(core.folder_hash(Path(p)) != record['installed_hash'] for p in paths) and not args.force:
            actions.append({'id': ident, 'status': 'failed: locally modified'})
            failed = True
            continue
        agents = [agent for agent, dirs in manifest['agent_discovery'].items()
                  if agent in dep.get('agents', []) and any(str(Path(core.expand(d)) / dep['skill']) in paths for d in dirs)]
        cmd = core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['add', '<staged checkout>', '--skill', dep['skill'], '-g', '-y', '-a'] + agents
        if args.dry_run:
            actions.append({'id': ident, 'status': 'planned: ' + ' '.join(cmd)})
            continue
        stamp = None
        mutation_started = False
        note = None
        try:
            if not agents:
                raise ValueError('no recorded agent discovery paths')
            before = dict(record, paths=paths)
            before_hashes = [core.folder_hash(Path(p)) for p in paths]
            stamp = backup.create(ident, before, dep['skill'])
            candidate = previous['commit']
            with staging.stage(dep, candidate) as (repo, _, staged_hash):
                git = core.command('RTB_UI_DESIGN_GIT_CMD', 'git')
                fetched = core.run(git + ['-C', str(repo), 'fetch', 'origin', installed], timeout=180)
                if not fetched or fetched.returncode:
                    raise ValueError('unable to fetch installed revision for review')
                diff = core.run(git + ['-C', str(repo), 'diff', '--name-only', installed, candidate], timeout=180)
                if not diff or diff.returncode:
                    raise ValueError('unable to prepare review notes')
                changed = [p for p in diff.stdout.splitlines() if p.lower().endswith(('.sh', '.ps1', '.py', '.js')) or Path(p).name == 'package.json' or 'hooks' in Path(p).parts]
                note = 'review notes: ' + candidate + '; executable/hook changes: ' + (', '.join(changed) if changed else 'none')
                cmd[cmd.index('<staged checkout>')] = str(repo)
                mutation_started = True
                result = core.run(cmd, timeout=180, telemetry=True)
                if not result or result.returncode or not all(mutate.verify(Path(p), dep['skill']) for p in paths):
                    raise ValueError('update or verification failed')
                hashes = [core.folder_hash(Path(p)) for p in paths]
                if any(after == before for before, after in zip(before_hashes, hashes)):
                    raise ValueError('no-op: content unchanged')
                if any(value != staged_hash for value in hashes):
                    raise ValueError('updated copies do not match staged skill')
                records[ident] = dict(record, paths=paths, installed_hash=staged_hash, installed_commit=candidate, commit=candidate, installed_at=mutate.now())
                core.atomic_write(core.STATE / 'state.json', state)
                mutation_started = False
                status = 'updated'
        except core.ProcessTreeTerminationError as error:
            records[ident] = record
            status = 'failed: ' + str(error) + '; backup retained; manual recovery required'
            failed = True
        except (OSError, ValueError, KeyError) as error:
            records[ident] = record
            status = 'failed: ' + str(error)
            if mutation_started and stamp:
                try:
                    backup.restore(ident, stamp, manifest, dep['skill'], paths)
                    status += '; restored backup'
                except (OSError, ValueError) as restore_error:
                    status += '; restore failed: ' + str(restore_error)
            failed = True
        action = {'id': ident, 'status': status, 'note': note}
        actions.append(action)
    if shared:
        audit_data, audit_error, _ = core.audit_check(core.audit_command(), args.offline, args.max_age)
        shared_ids = {d['id'] for d in deps if d['owner'] == 'rtb-financial-ui-audit'}
        shared_names = {d['name'] for d in deps if d['owner'] == 'rtb-financial-ui-audit'}
        outdated = any(item.get('name') in shared_ids | shared_names and item.get('update_status') == 'outdated' for item in (audit_data or {}).get('deps', []))
        if outdated:
            result, error = delegate(args)
            actions.append({'id': 'audit', 'status': result})
            failed |= error
        elif audit_error:
            actions.append({'id': 'audit', 'status': audit_error})
    if not args.dry_run:
        for action in actions:
            mutate.log(action)
    return {'actions': actions}, int(failed)


def rollback(manifest, args):
    deps = {d['id']: d for d in manifest['dependencies']}
    if not args.id:
        return {'actions': [{'id': ident, 'status': ', '.join(backup.available(ident))} for ident in deps if backup.available(ident)]}, 0
    dep = deps.get(args.id)
    if not dep or dep['owner'] != 'rtb-financial-ui-design' or dep['install_method'] != 'skills-cli':
        return {'error': 'unknown or unmanaged dependency: ' + args.id}, 2
    stamps = backup.available(args.id)
    stamp = args.to or (stamps[-1] if stamps else None)
    if stamp not in stamps:
        return {'error': 'backup not found'}, 1
    if args.dry_run:
        return {'actions': [{'id': args.id, 'status': 'planned rollback: ' + stamp}]}, 0
    state = core.load(core.STATE / 'state.json', {})
    record = state.get('deps', {}).get(args.id)
    if not record:
        return {'error': 'installation record not found'}, 1
    try:
        current = backup.create(args.id, record, dep['skill'])
        restored = backup.restore(args.id, stamp, manifest, dep['skill'], record.get('paths', []))
        if not restored.get('paths') or not all(mutate.verify(Path(p), dep['skill']) for p in restored['paths']):
            backup.restore(args.id, current, manifest, dep['skill'], record.get('paths', []))
            return {'error': 'rollback verification failed'}, 1
        state['deps'][args.id] = restored
        try:
            core.atomic_write(core.STATE / 'state.json', state)
        except (OSError, ValueError):
            backup.restore(args.id, current, manifest, dep['skill'], record.get('paths', []))
            raise
        action = {'id': args.id, 'status': 'restored: ' + stamp}
        mutate.log(action)
        return {'actions': [action]}, 0
    except (OSError, ValueError) as error:
        return {'error': 'rollback failed: ' + str(error)}, 1
