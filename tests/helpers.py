import json
import subprocess
import sys
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / 'rtb-financial-ui-design/scripts/rtb_design_deps.py'


def reviewed_update(test, home, env, candidate, *args):
    """Assert review is non-mutating, then run the same update with explicit approval."""
    state = Path(home) / 'state/state.json'
    record = json.loads(state.read_text())['deps']['base']
    def snapshot():
        return {p: {str(f.relative_to(Path(p))): f.read_bytes()
                    for f in Path(p).rglob('*') if f.is_file()}
                for p in record['paths']}
    before = snapshot()
    command = [sys.executable, str(CLI), 'update', 'base', *args]
    pending = subprocess.run(command, env=env, capture_output=True, text=True)
    test.assertEqual(pending.returncode, 0, (pending.stdout, pending.stderr))
    test.assertIn('review required', pending.stdout)
    diff = Path(home) / 'state/reviews' / ('base-' + candidate[:7] + '.diff')
    test.assertTrue(diff.is_file(), pending.stdout)
    test.assertIn('# candidate: ' + candidate, diff.read_text(encoding='utf-8'))
    test.assertEqual(snapshot(), before)
    return subprocess.run(command + ['--approve', candidate], env=env, capture_output=True, text=True)
