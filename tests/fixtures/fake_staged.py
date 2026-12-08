"""Isolated git and skills commands for staged-install integration tests."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

kind, *args = sys.argv[1:]
home = Path(os.environ['RTB_UI_DESIGN_USER_HOME'])
with (home / 'calls.jsonl').open('a', encoding='utf-8') as stream:
    stream.write(json.dumps([kind, *args]) + '\n')
if kind == 'git':
    if args[0] == 'ls-remote' and os.environ.get('FAKE_FAILURE'):
        sys.exit(1)
    if args[0] == 'ls-remote' and os.environ.get('FAKE_SLEEP'):
        time.sleep(float(os.environ['FAKE_SLEEP']))
    if args[0] == 'ls-remote':
        sequence = os.environ.get('FAKE_HEAD_SEQUENCE', '').split(',')
        calls = [json.loads(line) for line in (home / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        count = sum(call[:2] == ['git', 'ls-remote'] for call in calls)
        print((sequence[min(count - 1, len(sequence) - 1)] if sequence[0] else os.environ.get('FAKE_HEAD', 'a' * 40)) + '\tHEAD')
    elif args[0] == 'clone':
        Path(args[-1]).mkdir(parents=True, exist_ok=True)
    elif args[:1] == ['-C'] and args[2] == 'checkout':
        repo = Path(args[1])
        sha = args[-1]
        if os.environ.get('FAKE_CHECKOUT_FAIL'):
            sys.exit(1)
        (repo / '.fake-sha').write_text(sha, encoding='utf-8')
        for name in ('base', 'optional'):
            skill = repo / 'skills' / name
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_text('---\nname: ' + name + '\n---\n' + os.environ.get('FAKE_CONTENT_SHA', sha), encoding='utf-8')
    elif args[:1] == ['-C'] and args[2:4] == ['rev-parse', 'HEAD']:
        print((Path(args[1]) / '.fake-sha').read_text(encoding='utf-8'))
    elif args[:1] == ['-C'] and args[2] == 'fetch':
        pass
    elif args[:1] == ['-C'] and args[2:4] == ['diff', '--name-only']:
        print('skills/base/helper.py')
    else:
        sys.exit(2)
elif kind == 'skills' and args[0] == 'add':
    source = Path(args[1])
    name = args[args.index('--skill') + 1]
    if os.environ.get('FAKE_REREGISTER'):
        lock = home / '.agents/.skill-lock.json'
        data = json.loads(lock.read_text(encoding='utf-8'))
        data['skills']['base'] = {'source': 'foreign/repo', 'sourceType': 'github'}
        lock.write_text(json.dumps(data), encoding='utf-8')
    if not source.is_dir():
        sys.exit(2)
    dest = home / '.agents/skills' / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(source / 'skills' / name, dest)
    if os.environ.get('FAKE_BAD_NAME'):
        (dest / 'SKILL.md').write_text('---\nname: wrong\n---\n', encoding='utf-8')
    if 'claude-code' in args:
        link = home / '.claude/skills' / name
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(dest), str(link))
            else:
                link.symlink_to(dest, target_is_directory=True)
    if os.environ.get('FAKE_ADD_FAIL'):
        sys.exit(1)
    lock = home / '.agents/.skill-lock.json'
    data = json.loads(lock.read_text(encoding='utf-8')) if lock.exists() else {'version': 3, 'skills': {}, 'dismissed': {}}
    data['skills'][name] = {'source': str(source), 'sourceType': 'local'}
    lock.write_text(json.dumps(data), encoding='utf-8')
else:
    sys.exit(2)
