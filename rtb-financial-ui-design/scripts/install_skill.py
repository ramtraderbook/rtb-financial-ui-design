#!/usr/bin/env python3
"""Install or remove this skill's discovery links and command shims."""
import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='Show changes without applying them')
    parser.add_argument('--uninstall', action='store_true', help='Remove this skill’s links and shims')
    parser.add_argument('--bin-dir', type=Path, help='Shim directory (default: ~/bin)')
    args = parser.parse_args()
    home = Path(os.environ.get('RTB_UI_DESIGN_USER_HOME') or Path.home()).expanduser()
    bindir = args.bin_dir.expanduser() if args.bin_dir else home / 'bin'
    links = [home / root / 'skills' / NAME for root in ('.agents', '.claude')]
    script = SKILL / 'scripts' / 'rtb_design_deps.py'
    python = 'python' if os.name == 'nt' else 'python3'
    shims = {bindir / 'rtb-design-deps': '#!/bin/sh\nexec ' + python + ' ' + shlex.quote(str(script)) + ' "$@"\n'}
    if os.name == 'nt':
        python_cmd = 'python'
        script_cmd = str(script).replace('%', '%%')
        shims[bindir / 'rtb-design-deps.cmd'] = (
            '@echo off\r\nsetlocal\r\n'
            'for /f "tokens=2 delims=:" %%c in (\'chcp\') do set "oldcp=%%c"\r\n'
            'chcp 65001 >nul\r\n"' + python_cmd + '" "' + script_cmd + '" %*\r\n'
            'set "result=%errorlevel%"\r\nchcp %oldcp% >nul\r\nexit /b %result%\r\n'
        )

    # Validate all destinations before changing any of them.
    if os.path.lexists(bindir) and not bindir.is_dir():
        raise ValueError(f'refusing non-directory shim directory: {bindir}')
    for link in links:
        for ancestor in link.parent.parents:
            if redirected(ancestor):
                raise ValueError(f'refusing redirected discovery ancestor: {ancestor}')
        if redirected(link.parent):
            raise ValueError(f'refusing redirected discovery ancestor: {link.parent}')
        is_link = link.is_symlink() or (os.name == 'nt' and os.path.lexists(link)
            and os.lstat(link).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT)
        if os.path.lexists(link) and (not is_link or link.resolve() != SKILL):
            raise ValueError(f'refusing foreign link or directory: {link}')
    legacy = set()
    for path, content in shims.items():
        if os.path.lexists(path):
            data = path.read_bytes() if not path.is_symlink() and path.is_file() else b''
            try:
                if path.suffix == '.cmd':
                    prefix, suffix = content.split('"python"', 1)
                    interpreter = data.decode('utf-8').removeprefix(prefix).split('"', 2)[1]
                    old = prefix + '"' + interpreter + '"' + suffix if not any(c in interpreter.replace('%%', '') for c in '%\r\n') else ''
                else:
                    interpreter = shlex.split(data.decode('utf-8').split('\nexec ', 1)[1])[0]
                    old = content.replace('exec ' + python + ' ', 'exec ' + shlex.quote(interpreter) + ' ', 1)
                if os.path.isabs(interpreter.replace('%%', '%')) and data == old.encode('utf-8') and data != content.encode('utf-8'):
                    legacy.add(path)
            except (ValueError, IndexError, UnicodeError): pass
            if data != content.encode('utf-8') and path not in legacy: raise ValueError(f'refusing foreign shim: {path}')

    for link in links:
        print(f'{"remove" if args.uninstall else "link"}: {link}')
        if args.dry_run:
            continue
        if args.uninstall:
            if os.path.lexists(link):
                if os.name == 'nt' and not link.is_symlink():
                    os.rmdir(link)
                else:
                    link.unlink()
        elif not os.path.lexists(link):
            link.parent.mkdir(parents=True, exist_ok=True)
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(SKILL), str(link))
            else:
                link.symlink_to(SKILL, target_is_directory=True)
    for path, content in shims.items():
        print(f'{"remove" if args.uninstall else "write"}: {path}')
        if args.dry_run:
            continue
        if args.uninstall:
            if os.path.lexists(path):
                path.unlink()
        else:
            if not path.exists() or path in legacy:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
                        temporary = Path(file.name)
                        file.write(content.encode('utf-8'))
                    if path.suffix != '.cmd': temporary.chmod(0o755)
                    os.replace(temporary, path)
                finally:
                    if temporary is not None and temporary.exists(): temporary.unlink()
            if path.suffix != '.cmd':
                path.chmod(0o755)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(f'install_skill: {error}', file=sys.stderr)
        sys.exit(1)
