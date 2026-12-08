"""Prepare the pre-install review gate for a pinned skill revision."""
import re
import sys
from pathlib import PurePosixPath
from . import core


def validate(installed, candidate):
    if not all(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value) for value in (installed, candidate)):
        raise ValueError('invalid revision for review')


def summarize(repo, skill_path, installed, candidate):
    validate(installed, candidate)
    git = core.command('RTB_UI_DESIGN_GIT_CMD', 'git')
    prefix = git + ['-C', str(repo)]
    revision = installed + '..' + candidate
    def run(args):
        result = core.run(prefix + args, timeout=180)
        if not result or result.returncode:
            raise ValueError('unable to prepare review notes')
        return result.stdout
    changed = run(['diff', '--no-ext-diff', '--no-renames', '--name-status', '-z', revision, '--', skill_path])
    diffstat = run(['diff', '--no-ext-diff', '--stat', revision, '--', skill_path])
    tree = run(['ls-tree', '-r', '-z', candidate, '--', skill_path])
    executable = set()
    for entry in tree.split('\0'):
        if not entry:
            continue
        metadata, path = entry.split('\t', 1)
        if metadata.split()[0] == '100755':
            executable.add(path)
    parts = changed.split('\0')
    if parts and parts[-1] == '':
        parts.pop()
    if len(parts) % 2:
        raise ValueError('invalid review diff')
    entries = list(zip(parts[::2], parts[1::2]))
    dangerous = []
    for status, path in entries:
        if status.startswith('D'):
            continue
        p = PurePosixPath(path)
        if (p.suffix.lower() in ('.sh', '.ps1', '.bat', '.cmd', '.py', '.js', '.mjs')
                or p.name.lower() == 'package.json' or any(part.lower().startswith('hooks') for part in p.parts)
                or '.claude-plugin' in (part.lower() for part in p.parts) or path in executable):
            dangerous.append(path)
    summary = 'Pre-install review ' + revision + ':\n' + '\n'.join(f'{status}\t{path}' for status, path in entries) + '\n' + diffstat
    return summary, dangerous


def diff(repo, skill_path, installed, candidate):
    validate(installed, candidate)
    git = core.command('RTB_UI_DESIGN_GIT_CMD', 'git')
    result = core.run(git + ['-C', str(repo), 'diff', '--no-ext-diff', '--binary',
                             installed + '..' + candidate, '--', skill_path], timeout=180)
    if not result or result.returncode:
        raise ValueError('unable to prepare full review diff')
    return '# installed: ' + installed + '\n# candidate: ' + candidate + '\n' + result.stdout


def show(summary):
    print(summary, file=sys.stderr, flush=True)
