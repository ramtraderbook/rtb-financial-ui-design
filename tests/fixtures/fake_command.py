import json
import os
import sys
from pathlib import Path

kind = sys.argv[1]
marker = Path(os.environ['FAKE_CALLS'])
marker.parent.mkdir(parents=True, exist_ok=True)
with marker.open('a', encoding='utf-8') as stream:
    stream.write(kind + ' ' + ' '.join(sys.argv[2:]) + '\n')
if kind == 'git':
    if os.environ.get('FAKE_FAILURE'):
        sys.exit(1)
    print(os.environ.get('FAKE_COMMIT', 'abc123') + '\tHEAD')
elif kind == 'audit':
    if os.environ.get('FAKE_AUDIT_FAIL'):
        print('audit error', file=sys.stderr)
        sys.exit(7)
    print(json.dumps({'timestamp': '2026-01-01', 'deps': [{'name': 'playwright', 'resolved_path': None, 'check_method': 'offline', 'installed_version': None, 'update_status': 'update_available', 'message': 'test'}]}))
elif kind == 'skills':
    assert os.environ.get('DISABLE_TELEMETRY') == '1' and os.environ.get('DO_NOT_TRACK') == '1'
    print('\x1b[32mrgourley/financial-ui-suite@financial-ui-patterns 178 installs\x1b[0m\n└ https://skills.sh/rgourley/financial-ui-suite/financial-ui-patterns\n\nother/project@fresh 1,234 installs\n└ https://skills.sh/other/project/fresh')
