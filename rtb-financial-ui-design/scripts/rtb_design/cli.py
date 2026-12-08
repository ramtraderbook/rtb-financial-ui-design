import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from . import core


def main():
    parser = argparse.ArgumentParser(description='Inspect RTB design dependencies')
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--json', action='store_true')
    common.add_argument('--offline', action='store_true')
    common.add_argument('--max-age', type=int, default=360)
    common.add_argument('--dry-run', action='store_true')
    common.add_argument('--project')
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('status', 'doctor', 'check', 'discover', 'install', 'update', 'rollback'):
        p = sub.add_parser(name, parents=[common])
        if name == 'discover':
            p.add_argument('query')
        if name == 'check':
            p.add_argument('ids', nargs='*', metavar='ID', help='scope design probes; audit IDs are reported as delegated (default: all)')
        if name == 'install':
            p.add_argument('--include', action='append', default=[], metavar='ID')
            p.add_argument('--accept-unreviewed', action='store_true')
        if name == 'update':
            p.add_argument('ids', nargs='*')
            p.add_argument('--force', action='store_true')
            p.add_argument('--approve', metavar='FULL_SHA')
        if name == 'rollback':
            p.add_argument('id', nargs='?')
            p.add_argument('--to', metavar='TIMESTAMP')
    args = parser.parse_args()
    if args.operation == 'discover' and (not 1 <= len(args.query) <= 80 or args.query.startswith('-')
                                          or not all(c.isalpha() or c in '0123456789 ._/@+-' for c in args.query)):
        print('invalid discover query', file=sys.stderr)
        return 2
    if args.operation in ('install', 'update', 'rollback'):
        from contextlib import nullcontext
        from .lock import Lock, Locked
        from . import mutate
        try:
            if args.operation == 'rollback' and args.offline and not args.dry_run:
                from . import update
                core.state_file(strict=True)
                manifest = core.load(core.MANIFEST, {})
                if manifest.get('dependencies'):
                    output, code = update.rollback(manifest, args, preflight=True)
                    legacy_error = 'rollback failed: legacy backup verification requires network; rerun without --offline'
                    if output and output.get('error') == legacy_error:
                        if args.json:
                            print(json.dumps(output, indent=2), flush=True)
                        else:
                            print(legacy_error, file=sys.stderr)
                        return code
            with (nullcontext() if args.dry_run else Lock()):
                core.state_file(strict=True)
                manifest = core.load(core.MANIFEST, {})
                if not manifest.get('dependencies'):
                    print('Invalid dependency manifest', file=sys.stderr)
                    return 2
                try:
                    if args.operation == 'install':
                        output, code = mutate.install(manifest, args)
                    else:
                        from . import update
                        output, code = (update.update(manifest, args) if args.operation == 'update'
                                        else update.rollback(manifest, args))
                except core.ProcessTreeTerminationError as error:
                    print(error, file=sys.stderr, flush=True)
                    return 1
                if args.json:
                    print(json.dumps(output, indent=2), flush=True)
                else:
                    for action in output.get('actions', []):
                        print(f"{action['id']}: {action['status']}" + (f" ({action['note']})" if action.get('note') else '') + (f"; Gentle Shell: {action['gentle_shell']}" if action.get('gentle_shell') else '') + (f"; review diff: {action['review_path']}" if action.get('review_path') else '') + (f"; newly detected, not targeted: {', '.join(action['new_agents'])}" if action.get('new_agents') else ''), flush=True)
                    if output.get('error'):
                        print(output['error'], file=sys.stderr)
                return code
        except Locked as error:
            print(error, file=sys.stderr)
            return 3
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
    manifest = core.load(core.MANIFEST, {})
    if not manifest.get('dependencies'):
        print('Invalid dependency manifest', file=sys.stderr)
        return 2
    if args.operation == 'check' and args.ids:
        unknown = set(args.ids) - {d['id'] for d in manifest['dependencies']}
        if unknown:
            print('unknown dependency: ' + ', '.join(sorted(unknown)), file=sys.stderr)
            return 2
        manifest = dict(manifest, dependencies=[d for d in manifest['dependencies'] if d['id'] in args.ids])
    entries = core.inventory(manifest, args.project)
    missing = any(e['state'] in ('missing', 'incomplete') for e in entries)
    design_missing = any(d['owner'] == 'rtb-financial-ui-design' and d['priority'] == 'base' and e['state'] in ('missing', 'incomplete') for d, e in zip(manifest['dependencies'], entries))
    warnings = [e['id'] for d, e in zip(manifest['dependencies'], entries) if d['owner'] == 'rtb-financial-ui-audit' and d['priority'] == 'base' and e['state'] in ('shared-audit', 'not-configured')]
    output = {'dependencies': entries}
    exit_code = 0
    if args.operation == 'status':
        exit_code = int(missing)
    elif args.operation == 'check':
        output['dependencies'] = core.check(manifest, entries, args.offline, args.max_age, args.dry_run, scoped=bool(args.ids))
    elif args.operation == 'doctor':
        versions = {}
        for name in ('python', 'git', 'node', 'npx'):
            if args.offline and name == 'npx':
                versions[name] = None
                continue
            cmd = [sys.executable if name == 'python' else name, '--version']
            result = core.run(cmd)
            versions[name] = result.stdout.strip() if result and result.returncode == 0 else None
        skills = None if args.offline else core.run(core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['--version'], timeout=20, telemetry=True)
        output.update(versions=versions, skills_cli_reachable=None if args.offline else bool(skills and skills.returncode == 0),
                      agents={name: (core.HOME / path).exists() for name, path in {'claude-code': '.claude', 'codex': '.codex', 'pi': '.pi', 'gentle-shell': '.gentle-shell/agent', 'agents': '.agents'}.items()},
                      self_discoverable={agent: any((Path(core.expand(d)) / manifest['self']['name']).is_dir() for d in dirs) for agent, dirs in manifest['agent_discovery'].items()},
                      audit_available=bool(core.audit_command()), audit_path=core.audit_command()[0] if core.audit_command() else None,
                      gentle_pi_present=any(e['paths'] for e in entries if e['owner'] == 'gentle-shell'),
                      gentle_pi_version=next((e['version'] for e in entries if e.get('version') and e['owner'] == 'gentle-shell'), None),
                      gentle_pi_stale=max((e.get('stale_copies', 0) for e in entries if e['owner'] == 'gentle-shell'), default=0),
                      warnings=warnings, next_step='run: rtb-design-deps install' if design_missing else None)
        exit_code = int(design_missing)
    else:
        output = {'candidates': []}
        if args.offline:
            output['reason'] = 'offline'
        else:
            result = core.run(core.command('RTB_UI_DESIGN_SKILLS_CMD', 'npx -y skills') + ['find', args.query], telemetry=True)
            if not result or result.returncode:
                output['reason'] = 'skills CLI unavailable'
            else:
                text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', result.stdout)
                pattern = r'([^\s@]+/[^\s@]+)@([^\s]+)\s+([\d,]+)\s+installs[^\n]*\n[^\n]*(https?://\S+)'
                for source, skill, installs, url in re.findall(pattern, text):
                    output['candidates'].append(dict(source=source, skill=skill, installs=int(installs.replace(',', '')), url=url, already_known=any(d['source'] == source and d['skill'] == skill for d in manifest['dependencies'])))
    if args.json:
        print(json.dumps(output, indent=2))
    elif args.operation == 'discover':
        print('SOURCE  SKILL  INSTALLS  URL')
        for item in output['candidates']:
            print(f"{item['source']}  {item['skill']}  {item['installs']}  {item['url']}")
        print(f"Summary: {len(output['candidates'])} candidates" + (f" ({output['reason']})" if 'reason' in output else ''))
    else:
        rows = [('ID', 'STATE', 'OWNER', 'VERSION/COMMIT', 'UPDATE STATUS')]
        for item in output['dependencies']:
            commit = item['installed'].get('commit')
            version = item.get('version') or (commit[:7] if commit else item['installed'].get('version')) or '-'
            rows.append((item['id'], item['state'], item['owner'], version, item.get('update_status', '-') + (f" ({item['note']})" if item.get('note') else '')))
        widths = [max(len(str(row[i])) for row in rows) for i in range(4)]
        for row in rows:
            print('  '.join(str(value).ljust(widths[i]) if i < 4 else str(value) for i, value in enumerate(row)))
        if args.operation == 'doctor':
            print('Tools: ' + ', '.join(f'{k}={"skipped (offline)" if k == "npx" and args.offline else v or "unavailable"}' for k, v in output['versions'].items()))
            print('Agents: ' + ', '.join(f'{k}={"yes" if v else "no"}' for k, v in output['agents'].items()))
            print('Self: ' + ', '.join(f'{k}={"discoverable" if v else "missing"}' for k, v in output['self_discoverable'].items()))
            audit_path = output['audit_path']
            audit_status = 'missing' if not audit_path else 'ok' if shutil.which(audit_path) else 'failed: not found'
            print(f'Audit CLI: {audit_path or "-"} ({audit_status})')
            print(f"Gentle-pi: {output['gentle_pi_version'] or 'not found'} (+{output['gentle_pi_stale']} stale store copies)")
            for name in warnings:
                print(f'{name}: missing (owned by rtb-financial-ui-audit; run: rtb-ui-update install/update)')
        print(f"Summary: {len(entries)} dependencies; {sum(e['state'] == 'missing' for e in entries)} missing; {len(warnings)} shared warnings" + (f"; {output['next_step']}" if output.get('next_step') else ''))
    return exit_code
