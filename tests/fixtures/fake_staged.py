"""Isolated git and skills commands for staged-install integration tests."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

kind, *args = sys.argv[1:]
home = Path(os.environ['RTB_UI_DESIGN_USER_HOME'])
with (home / 'calls.jsonl').open('a', encoding='utf-8') as stream:
    stream.write(json.dumps([kind, *args]) + '\n')
if kind == 'git':
    if os.environ.get('FAKE_REAL_GIT'):
        args = [os.environ['FAKE_REAL_SOURCE'] if arg == 'https://github.com/example/repo' else arg for arg in args]
        sys.exit(subprocess.run([os.environ['FAKE_REAL_GIT'], *args]).returncode)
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
        repo = Path(args[-1])
        repo.mkdir(parents=True, exist_ok=True)
        pack = repo / '.git/objects/pack'
        pack.mkdir(parents=True)
        readonly = pack / 'fixture.idx'
        readonly.write_text('fixture', encoding='utf-8')
        readonly.chmod(0o444)
    elif args[:1] == ['-C'] and args[2] == 'checkout':
        repo = Path(args[1])
        sha = args[-1]
        if os.environ.get('FAKE_CHECKOUT_FAIL'):
            sys.exit(1)
        (repo / '.fake-sha').write_text(sha, encoding='utf-8')
        if os.environ.get('FAKE_RACE_DEST'):
            foreign = home / '.codex/skills/base'
            foreign.mkdir(parents=True, exist_ok=True)
            (foreign / 'foreign').write_text('other installer', encoding='utf-8')
        if os.environ.get('FAKE_RACE_LINK'):
            canonical = home / '.agents/skills/base'
            canonical.mkdir(parents=True, exist_ok=True)
            foreign = home / '.codex/skills/base'
            foreign.parent.mkdir(parents=True, exist_ok=True)
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(canonical), str(foreign))
            else:
                foreign.symlink_to(canonical, target_is_directory=True)
            canonical.rmdir()
        for name in ('base', 'optional'):
            skill = repo / 'skills' / name
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_text('---\nname: ' + name + '\n---\n' + os.environ.get('FAKE_CONTENT_SHA', sha), encoding='utf-8')
    elif args[:1] == ['-C'] and args[2:4] == ['rev-parse', 'HEAD']:
        print((Path(args[1]) / '.fake-sha').read_text(encoding='utf-8'))
    elif args[:1] == ['-C'] and args[2] == 'fetch':
        pass
    elif args[:1] == ['-C'] and args[2] == 'diff':
        if '--name-status' in args:
            name = 'skills/base/helper.py' if os.environ.get('FAKE_REVIEW_SCRIPT') else 'skills/base/SKILL.md'
            sys.stdout.write('M\0' + name + '\0')
        elif '--stat' in args:
            print(' skills/base/SKILL.md | 1 +')
        elif '--binary' in args:
            print('diff --git a/skills/base/SKILL.md b/skills/base/SKILL.md\n+new instructions')
        else:
            sys.exit(2)
    elif args[:1] == ['-C'] and args[2] == 'ls-tree':
        print('', end='')
    else:
        sys.exit(2)
elif kind == 'skills' and args[0] == 'add':
    agents = args[args.index('-a') + 1:] if '-a' in args else []
    if set(agents) - {'codex', 'claude-code', 'pi'}:
        print('[SKILLS_INVALID_AGENTS] Invalid agents', file=sys.stderr)
        sys.exit(1)
    source = Path(args[1])
    name = args[args.index('--skill') + 1]
    if os.environ.get('FAKE_REREGISTER'):
        lock = home / '.agents/.skill-lock.json'
        data = json.loads(lock.read_text(encoding='utf-8'))
        data['skills']['base'] = {'source': 'foreign/repo', 'sourceType': 'github'}
        lock.write_text(json.dumps(data), encoding='utf-8')
    if not source.is_dir():
        sys.exit(2)
    dest = home / ('external' if os.environ.get('FAKE_EXTERNAL_TARGET') else '.agents/skills') / name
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
