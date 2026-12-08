#!/usr/bin/env python3
"""Install or remove this skill's discovery links and command shims."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import tempfile

SKILL = Path(__file__).resolve().parent.parent
NAME = SKILL.name


def redirected(path):
    if path.is_symlink():
        return True
    if os.name == 'nt' and os.path.lexists(path):
        return bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return False


def publish(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
        if executable:
            temporary.chmod(0o755)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='Show changes without applying them')
    parser.add_argument('--uninstall', action='store_true', help='Remove this skill’s links and shims')
    parser.add_argument('--bin-dir', type=Path, help='Shim directory (default: ~/bin)')
    args = parser.parse_args()
    home = Path(os.path.abspath(Path(os.environ.get('RTB_UI_DESIGN_USER_HOME') or Path.home()).expanduser()))
    bindir = Path(os.path.abspath(args.bin_dir.expanduser() if args.bin_dir else home / 'bin'))
    links = [home / root / 'skills' / NAME for root in ('.agents', '.claude')]
    record_path = home / '.rtb-financial-ui-design' / 'install-record.json'
    try:
        record = json.loads(record_path.read_text(encoding='utf-8'))
        if not isinstance(record, dict) or not all(isinstance(record.get(k), dict) and all(isinstance(a, str) and isinstance(b, str) for a, b in record[k].items()) for k in ('shims', 'links')):
            raise ValueError('invalid record')
    except (OSError, ValueError, UnicodeError):
        record = {'shims': {}, 'links': {}}
    for key in ('shims', 'links'):
        record[key] = {path: value for path, value in record[key].items() if os.path.isabs(path)}
    script = SKILL / 'scripts' / 'rtb_design_deps.py'
    shell = '#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' ' + shlex.quote(str(script)) + ' "$@"\n'
    shims = {bindir / 'rtb-design-deps': shell.encode('utf-8')}
    previous = {bindir / 'rtb-design-deps': shell.encode('utf-8')}
    if os.name == 'nt':
        python_cmd = sys.executable.replace('%', '%%')
        script_cmd = str(script).replace('%', '%%')
        cmd = ('@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
               'for /f "tokens=2 delims=:" %%c in (\'chcp\') do set "oldcp=%%c"\r\n'
               'chcp 65001 >nul\r\n"' + python_cmd + '" "' + script_cmd + '" %*\r\n'
               'set "result=%errorlevel%"\r\nchcp %oldcp% >nul\r\nexit /b %result%\r\n')
        path = bindir / 'rtb-design-deps.cmd'
        shims[path] = cmd.encode('utf-8')
        previous[path] = (cmd.replace('setlocal DisableDelayedExpansion\r\n', 'setlocal\r\n').encode('utf-8'),
                          ('@echo off\r\n"' + sys.executable + '" "' + str(script) + '" %*\r\n').encode('utf-8'))
    if args.uninstall:
        for path in record['shims']:
            shims.setdefault(Path(path), None)
        for path, target in record['links'].items():
            if target == str(SKILL) and Path(path) not in links:
                links.append(Path(path))

    # Check every ancestor before creating anything, including absent destinations.
    for directory in [bindir, record_path.parent] + [link.parent for link in links] + [path.parent for path in shims]:
        for ancestor in (directory, *directory.parents):
            if redirected(ancestor):
                raise ValueError(f'refusing redirected ancestor: {ancestor}')
            if os.path.lexists(ancestor) and not ancestor.is_dir():
                raise ValueError(f'refusing non-directory {"shim directory" if ancestor == bindir else "ancestor"}: {ancestor}')
    for link in links:
        is_link = link.is_symlink() or (os.name == 'nt' and os.path.lexists(link)
            and os.lstat(link).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT)
        if os.path.lexists(link) and (not is_link or link.resolve() != SKILL):
            raise ValueError(f'refusing foreign link or directory: {link}')
    for path, content in shims.items():
        if os.path.lexists(path):
            data = path.read_bytes() if not redirected(path) and path.is_file() else None
            digest = hashlib.sha256(data).hexdigest() if data is not None else None
            old = previous.get(path)
            if data is None or not (data == content or data == old or isinstance(old, tuple) and data in old or digest == record['shims'].get(str(path))):
                raise ValueError(f'refusing foreign shim: {path}')

    for link in links:
        if args.uninstall and record['links'].get(str(link)) != str(SKILL):
            if os.path.lexists(link):
                print(f'left (not recorded): {link}')
            continue
        print(f'{"remove" if args.uninstall else "link"}: {link}')
        if args.dry_run:
            continue
        if args.uninstall:
            if os.path.lexists(link):
                if os.name == 'nt' and not link.is_symlink():
                    os.rmdir(link)
                else:
                    link.unlink()
            record['links'].pop(str(link), None)
        else:
            if not os.path.lexists(link):
                link.parent.mkdir(parents=True, exist_ok=True)
                if os.name == 'nt':
                    import _winapi
                    _winapi.CreateJunction(str(SKILL), str(link))
                else:
                    link.symlink_to(SKILL, target_is_directory=True)
            record['links'][str(link)] = str(SKILL)
    for path, content in shims.items():
        print(f'{"remove" if args.uninstall else "write"}: {path}')
        if args.dry_run:
            continue
        if args.uninstall:
            if os.path.lexists(path):
                path.unlink()
            record['shims'].pop(str(path), None)
        else:
            if not path.exists() or path.read_bytes() != content:
                publish(path, content, path.suffix != '.cmd')
            if path.suffix != '.cmd':
                path.chmod(0o755)
            record['shims'][str(path)] = hashlib.sha256(content).hexdigest()
    if not args.dry_run:
        publish(record_path, (json.dumps(record, indent=2, sort_keys=True) + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(f'install_skill: {error}', file=sys.stderr)
        sys.exit(1)
