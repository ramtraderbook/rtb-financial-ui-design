import datetime
import json
import shutil
import uuid
import warnings
from pathlib import Path
from . import core


def create(ident, record):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    root = core.STATE / 'backups' / ident / stamp
    root.mkdir(parents=True)
    copies = []
    for index, value in enumerate(dict.fromkeys(record.get('paths', []))):
        path = Path(value)
        if path.is_dir():
            key = str(index)
            shutil.copytree(path, root / key, symlinks=True)
            copies.append({'key': key, 'path': str(path)})
    meta = {'record': record, 'copies': copies}
    core.atomic_write(root / 'meta.json', meta)
    return stamp


def available(ident):
    root = core.STATE / 'backups' / ident
    return sorted(p.name for p in root.iterdir() if p.is_dir() and (p / 'meta.json').is_file()) if root.is_dir() else []


def restore(ident, stamp):
    root = core.STATE / 'backups' / ident / stamp
    meta = core.load(root / 'meta.json', None)
    if not isinstance(meta, dict) or not meta.get('copies'):
        raise ValueError('invalid backup')
    prepared = []
    swapped = []
    token = uuid.uuid4().hex
    try:
        for item in meta['copies']:
            path = Path(item['path'])
            source = root / item['key']
            if not source.is_dir():
                raise ValueError('backup copy missing')
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + '.rtb-new-' + token)
            old = path.with_name(path.name + '.rtb-old-' + token)
            prepared.append((path, temporary, old))
            shutil.copytree(source, temporary, symlinks=True)
        for path, temporary, old in prepared:
            had_original = path.exists() or path.is_symlink()
            if had_original:
                path.rename(old)
            try:
                temporary.rename(path)
            except OSError:
                if had_original:
                    old.rename(path)
                raise
            swapped.append((path, old, had_original))
    except (OSError, ValueError):
        for path, old, had_original in reversed(swapped):
            if path.is_symlink() or path.is_file():
                path.unlink()
            elif path.exists():
                shutil.rmtree(path)
            if had_original:
                old.rename(path)
        raise
    finally:
        for _, temporary, _ in prepared:
            if temporary.exists():
                shutil.rmtree(temporary, ignore_errors=True)
    for _, old, had_original in swapped:
        if had_original:
            try:
                if old.is_symlink() or old.is_file():
                    old.unlink()
                else:
                    shutil.rmtree(old)
            except OSError as error:
                warnings.warn(f'could not remove old backup {old}: {error}', RuntimeWarning)
    return meta['record']
