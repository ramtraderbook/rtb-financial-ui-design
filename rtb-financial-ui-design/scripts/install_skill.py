#!/usr/bin/env python3
"""Install or remove this skill's discovery links and command shims."""
import argparse
import os
from pathlib import Path
import shlex
import sys


SKILL = Path(__file__).resolve().parent.parent
NAME = SKILL.name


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
    shims = {bindir / 'rtb-design-deps': '#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' ' + shlex.quote(str(script)) + ' "$@"\n'}
    if os.name == 'nt':
        python_cmd = sys.executable.replace('%', '%%')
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
        is_link = link.is_symlink() or (os.name == 'nt' and link.is_junction())
        if os.path.lexists(link) and (not is_link or link.resolve() != SKILL):
            raise ValueError(f'refusing foreign link or directory: {link}')
    for path, content in shims.items():
        if os.path.lexists(path):
            if path.is_symlink() or not path.is_file() or path.read_bytes() != content.encode('utf-8'):
                raise ValueError(f'refusing foreign shim: {path}')

    for link in links:
        print(f'{"remove" if args.uninstall else "link"}: {link}')
        if args.dry_run:
            continue
        if args.uninstall:
            if os.path.lexists(link):
                if os.name == 'nt' and link.is_junction():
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
        elif not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode('utf-8'))
            if path.suffix != '.cmd':
                path.chmod(0o755)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        print(f'install_skill: {error}', file=sys.stderr)
        sys.exit(1)
