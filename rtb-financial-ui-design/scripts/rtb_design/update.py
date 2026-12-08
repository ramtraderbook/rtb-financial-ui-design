import json
import re
import time
from pathlib import Path
from . import backup, core, mutate, review, staging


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
    if getattr(args, 'approve', None) and len(args.ids) != 1:
        return {'error': '--approve requires exactly one dependency id'}, 2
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
        if record:
            try:
                backup.validate_link_targets(record.get('paths', []))
            except (OSError, ValueError) as error:
                actions.append({'id': ident, 'status': 'failed: ' + str(error)})
                failed = True
                continue
        if not entry['paths']:
            actions.append({'id': ident, 'status': 'not installed'})
            continue
        if args.offline:
            actions.append({'id': ident, 'status': 'skipped: offline'})
            continue
        previous = cache.get(ident, {})
        if not getattr(args, 'approve', None) and time.time() - previous.get('timestamp', 0) >= args.max_age * 60:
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
        paths = list(dict.fromkeys(record.get('paths', [])))
        allowed = {Path(core.expand(directory)).resolve() for dirs in manifest['agent_discovery'].values() for directory in dirs}
        if any(not isinstance(p, str) or not Path(p).is_absolute() or Path(p).name != dep['skill']
               or Path(p).parent.resolve() not in allowed for p in paths):
            actions.append({'id': ident, 'status': 'failed: invalid recorded destination'})
            failed = True
            continue
        if not paths or any(not Path(p).is_dir() for p in paths):
            actions.append({'id': ident, 'status': 'failed: installed path missing'})
            failed = True
            continue
        if any(backup.contains_nested_links(Path(p)) for p in paths):
            actions.append({'id': ident, 'status': 'failed: nested skill link; manual action required'})
            failed = True
            continue
        baseline = record['installed_hash']
        if not isinstance(baseline, str) or not re.fullmatch(r'v2:[0-9a-f]{64}', baseline):
            try:
                with staging.stage(dep, installed) as (_, _, verified_hash):
                    if any(core.folder_hash(Path(p)) != verified_hash for p in paths):
                        raise ValueError('legacy baseline does not match installed revision')
            except (OSError, ValueError, KeyError) as error:
                actions.append({'id': ident, 'status': 'failed: legacy baseline verification: ' + str(error)})
                failed = True
                continue
        elif any(core.folder_hash(Path(p)) != baseline for p in paths) and not args.force:
            actions.append({'id': ident, 'status': 'failed: locally modified'})
            failed = True
            continue
        owned = set(paths)
        candidates = [agent for agent in dep.get('agents', []) if any(
            str(Path(core.expand(directory)) / dep['skill']) in owned
            for directory in manifest['agent_discovery'].get(agent, []))]
        recorded_agents = record.get('agents')
        if recorded_agents is None:
            # Shared discovery directories cannot establish which installer was used.
            recorded_agents = candidates if len(candidates) == 1 else []
        agents = [agent for agent in candidates if agent in recorded_agents and agent != 'gentle-shell']
        canonical = str(core.HOME / '.agents/skills' / dep['skill'])
        covered = ('covered by canonical ~/.agents/skills' if canonical in owned and
                   'gentle-shell' in dep.get('agents', []) and
                   ('gentle-shell' in recorded_agents or (core.HOME / '.gentle-shell').exists()) else None)
        if not agents:
            actions.append({'id': ident, 'status': 'failed: ambiguous or missing recorded agent topology'})
            failed = True
            continue
        if any(agent not in ('codex', 'claude-code', 'pi') for agent in agents):
            actions.append({'id': ident, 'status': 'failed: unsupported installer agent; manual action required'})
            failed = True
            continue
        markers = {'codex': '.codex', 'claude-code': '.claude', 'pi': '.pi', 'gentle-shell': '.gentle-shell'}
        new_agents = [agent for agent, marker in markers.items() if agent in dep.get('agents', [])
                      and agent not in recorded_agents and not (agent == 'gentle-shell' and covered) and (core.HOME / marker).exists()]
        candidate = getattr(args, 'approve', None) or previous.get('commit')
        if installed == candidate and not getattr(args, 'approve', None):
            actions.append({'id': ident, 'status': 'up-to-date', 'new_agents': new_agents, 'gentle_shell': covered})
            continue
        cmd = core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['add', '<staged checkout>', '--skill', dep['skill'], '-g', '-y', '-a'] + agents
        if args.dry_run:
            actions.append({'id': ident, 'status': 'planned: ' + ' '.join(cmd), 'new_agents': new_agents, 'gentle_shell': covered})
            continue
        stamp = None
        mutation_started = False
        note = None
        try:
            if not agents:
                raise ValueError('no recorded agent discovery paths')
            review.validate(installed, candidate)
            with staging.stage(dep, candidate) as (repo, _, staged_hash):
                git = core.command('RTB_UI_DESIGN_GIT_CMD', 'git')
                fetched = core.run(git + ['-C', str(repo), 'fetch', 'origin', installed], timeout=180)
                if not fetched or fetched.returncode:
                    raise ValueError('unable to fetch installed revision for review')
                note, dangerous = review.summarize(repo, dep['skill_path'], installed, candidate)
                note += '\nExecutable/hook changes: ' + (', '.join(dangerous) if dangerous else 'none')
                review.show(note)
                full_diff = review.diff(repo, dep['skill_path'], installed, candidate)
                review_path = core.STATE / 'reviews' / (ident + '-' + candidate[:7] + '.diff')
                approval = getattr(args, 'approve', None)
                if approval:
                    if not review_path.is_file() or review_path.read_text(encoding='utf-8') != full_diff:
                        raise ValueError('approval requires matching full revision review diff')
                elif candidate != dep.get('reviewed_commit'):
                    review_path.parent.mkdir(parents=True, exist_ok=True)
                    review_path.write_text(full_diff, encoding='utf-8')
                    actions.append({'id': ident, 'status': 'review required', 'review_path': str(review_path), 'note': note, 'new_agents': new_agents, 'gentle_shell': covered})
                    continue
                backup.validate_link_targets(paths)
                before = dict(record, paths=paths)
                stamp = backup.create(ident, before, dep['skill'])
                cmd[cmd.index('<staged checkout>')] = str(repo)
                backup.validate_link_targets(paths)
                mutation_started = True
                result = core.run(cmd, timeout=180, telemetry=True)
                if not result or result.returncode or not all(mutate.verify(Path(p), dep['skill']) for p in paths):
                    raise ValueError('update or verification failed')
                hashes = [core.folder_hash(Path(p)) for p in paths]
                if any(value != staged_hash for value in hashes):
                    raise ValueError('updated copies do not match staged skill')
                records[ident] = dict(record, paths=paths, installed_hash=staged_hash, installed_commit=candidate, commit=candidate, installed_at=mutate.now())
                core.atomic_write(core.STATE / 'state.json', state)
                mutation_started = False
                status = 'updated'
        except core.ProcessTreeTerminationError as error:
            records[ident] = record
            status = 'failed: ' + str(error) + '; backup retained; manual recovery required'
            action = {'id': ident, 'status': status, 'note': note}
            actions.append(action)
            if not args.dry_run:
                for action in actions:
                    mutate.log(action)
            return {'actions': actions}, 1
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
        action = {'id': ident, 'status': status, 'note': note, 'new_agents': new_agents, 'gentle_shell': covered}
        actions.append(action)
    if shared:
        audit_data, audit_error, _ = core.audit_check(core.audit_command(), args.offline, args.max_age)
        shared_ids = {d['id'] for d in deps if d['owner'] == 'rtb-financial-ui-audit'}
        shared_names = {d['name'] for d in deps if d['owner'] == 'rtb-financial-ui-audit'}
        outdated = any(item.get('name') in shared_ids | shared_names and item.get('update_status') in ('outdated', 'update_available') for item in (audit_data or {}).get('deps', []))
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


def rollback(manifest, args, preflight=False):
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
        if getattr(args, 'offline', False):
            meta = core.load(core.STATE / 'backups' / args.id / stamp / 'meta.json', {})
            if any(not isinstance(item.get('hash'), str) or not item['hash'].startswith('v2:')
                   for item in meta.get('copies', []) if isinstance(item, dict) and 'key' in item):
                raise ValueError('legacy backup verification requires network; rerun without --offline')
        if preflight:
            return None, None
        current = backup.create(args.id, record, dep['skill'])
        restore_info = {}
        restored = backup.restore(args.id, stamp, manifest, dep['skill'], record.get('paths', []), restore_info)
        if not restored.get('paths') or not all(mutate.verify(Path(p), dep['skill']) for p in restored['paths']):
            backup.restore(args.id, current, manifest, dep['skill'], record.get('paths', []))
            return {'error': 'rollback verification failed'}, 1
        state['deps'][args.id] = restored
        try:
            core.atomic_write(core.STATE / 'state.json', state)
        except (OSError, ValueError):
            backup.restore(args.id, current, manifest, dep['skill'], record.get('paths', []))
            raise
        revision = restore_info.get('verified_revision')
        action = {'id': args.id, 'status': ('restored verified revision ' + revision[:7] if revision else 'restored local snapshot') + ': ' + stamp}
        mutate.log(action)
        return {'actions': [action]}, 0
    except (OSError, ValueError) as error:
        return {'error': 'rollback failed: ' + str(error)}, 1
