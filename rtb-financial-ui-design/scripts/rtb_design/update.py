import json
import time
from pathlib import Path
from . import backup, core, mutate


def delegate(args):
    audit = core.audit_command()
    if not audit:
        return 'delegated: rtb-financial-ui-audit not available; run its installer', False
    cmd = audit + ['update', '--json'] + (['--dry-run'] if args.dry_run else []) + (['--offline'] if args.offline else [])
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
        installed = (record or {}).get('commit') or entry['installed'].get('commit')
        if not installed or not record or not record.get('installed_hash'):
            actions.append({'id': ident, 'status': 'failed: unknown installation baseline'})
            failed = True
            continue
        if installed == previous.get('commit'):
            actions.append({'id': ident, 'status': 'up-to-date'})
            continue
        paths = list(dict.fromkeys(record.get('paths', []) + entry['paths']))
        if not paths or any(not Path(p).is_dir() for p in paths):
            actions.append({'id': ident, 'status': 'failed: installed path missing'})
            failed = True
            continue
        if any(core.folder_hash(Path(p)) != record['installed_hash'] for p in paths) and not args.force:
            actions.append({'id': ident, 'status': 'failed: locally modified'})
            failed = True
            continue
        cmd = core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['update', dep['skill'], '-g', '-y']
        if args.dry_run:
            actions.append({'id': ident, 'status': 'planned: ' + ' '.join(cmd)})
            continue
        try:
            before = dict(record, paths=paths)
            stamp = backup.create(ident, before)
            result = core.run(cmd, timeout=180, telemetry=True)
            if not result or result.returncode or not all(mutate.verify(Path(p), dep['skill']) for p in paths):
                backup.restore(ident, stamp)
                status = 'rolled-back: update or verification failed'
                failed = True
            else:
                records[ident] = dict(record, paths=paths, installed_hash=core.folder_hash(Path(paths[0])), commit=previous['commit'], installed_at=mutate.now())
                core.atomic_write(core.STATE / 'state.json', state)
                status = 'updated'
        except (OSError, ValueError) as error:
            status = 'failed: ' + str(error)
            failed = True
        action = {'id': ident, 'status': status}
        actions.append(action)
    if shared:
        result, error = delegate(args)
        actions.append({'id': 'audit', 'status': result})
        failed |= error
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
        current = backup.create(args.id, record)
        restored = backup.restore(args.id, stamp)
        if not restored.get('paths') or not all(mutate.verify(Path(p), dep['skill']) for p in restored['paths']):
            backup.restore(args.id, current)
            return {'error': 'rollback verification failed'}, 1
        state['deps'][args.id] = restored
        core.atomic_write(core.STATE / 'state.json', state)
        action = {'id': args.id, 'status': 'restored: ' + stamp}
        mutate.log(action)
        return {'actions': [action]}, 0
    except (OSError, ValueError) as error:
        return {'error': 'rollback failed: ' + str(error)}, 1
