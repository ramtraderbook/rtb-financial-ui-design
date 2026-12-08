import json
import os
import sys
import time
from pathlib import Path

kind, *args = sys.argv[1:]
home = Path(os.environ['RTB_UI_DESIGN_USER_HOME'])
with (home / 'calls').open('a', encoding='utf-8') as stream:
    stream.write(kind + ' ' + ' '.join(args) + '\n')
if kind == 'git':
    if os.environ.get('FAKE_FAILURE'):
        sys.exit(1)
    changed = os.environ.get('FAKE_COMMIT_AFTER_INSTALL') if (home / 'installed-marker').exists() else None
    print((changed or os.environ.get('FAKE_COMMIT', 'abc123')) + '\tHEAD')
elif kind == 'audit':
    print(json.dumps({'deps': []}))
elif kind == 'skills':
    if os.environ.get('FAKE_SLEEP'):
        time.sleep(float(os.environ['FAKE_SLEEP']))
    assert os.environ.get('DISABLE_TELEMETRY') == '1'
    assert os.environ.get('DO_NOT_TRACK') == '1'
    if args[0] == 'update':
        assert len(args) > 1 and not args[1].startswith('-')
        name = args[1]
        if os.environ.get('FAKE_NOOP'):
            sys.exit(0)
        for path in (home / '.agents/skills' / name, home / '.claude/skills' / name):
            if path.exists():
                (path / 'SKILL.md').write_text('---\nname: ' + ('wrong' if os.environ.get('FAKE_BAD_NAME') else name) + '\n---\nupdated\n', encoding='utf-8')
        if os.environ.get('FAKE_UPDATE_FAIL'):
            sys.exit(1)
    else:
        name = args[args.index('--skill') + 1]
        (home / 'installed-marker').touch()
        source = args[1]
        lock_path = home / '.agents/.skill-lock.json'
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock = json.loads(lock_path.read_text()) if lock_path.exists() else {'version': 3, 'skills': {}}
        lock['skills'][name] = {'source': source, 'sourceUrl': 'https://github.com/' + source}
        lock_path.write_text(json.dumps(lock), encoding='utf-8')
        for agent in args[args.index('-a') + 1:]:
            path = home / ('.claude/skills' if agent == 'claude-code' else '.agents/skills') / name
            path.mkdir(parents=True, exist_ok=True)
            (path / 'SKILL.md').write_text('---\nname: ' + name + '\n---\n', encoding='utf-8')
