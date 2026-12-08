import datetime
import json
import os
import shutil
import uuid
import warnings
from pathlib import Path
from . import core


def is_junction(path):
    return getattr(path, 'is_junction', lambda: False)()


def is_link(path):
    return os.path.islink(path) or is_junction(path)


def remove(path):
    if is_junction(path):
        os.rmdir(path)
    elif os.path.islink(path) or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def read_lock():
    path = core.HOME / '.agents/.skill-lock.json'
    if not path.exists():
        return {'version': 3, 'skills': {}, 'dismissed': {}}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('skills'), dict):
            raise ValueError('invalid lock structure')
        return data
    except (OSError, ValueError, UnicodeError) as error:
        raise ValueError('invalid skills lock') from error


def create(ident, record, skill=None):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    root = core.STATE / 'backups' / ident / stamp
    root.mkdir(parents=True)
    copies = []
    for index, value in enumerate(dict.fromkeys(record.get('paths', []))):
        path = Path(value)
        if is_link(path):
            target = str(path.resolve())
            copies.append({'path': str(path), 'target': target,
                           'kind': 'junction' if is_junction(path) else 'symlink'})
        elif path.is_dir():
            key = str(index)
            shutil.copytree(path, root / key, symlinks=True)
            copies.append({'key': key, 'path': str(path)})
    real_paths = {str(Path(item['path']).resolve()) for item in copies if 'key' in item}
    if any(item.get('target') not in real_paths for item in copies if 'target' in item):
        raise ValueError('linked skill target is not a recorded directory')
    meta = {'record': record, 'copies': copies}
    if skill is not None:
        lock = read_lock()
        meta['lock_entry'] = lock['skills'].get(skill)
        meta['lock_skill'] = skill
    core.atomic_write(root / 'meta.json', meta)
    return stamp


def available(ident):
    root = core.STATE / 'backups' / ident
    return sorted(p.name for p in root.iterdir() if p.is_dir() and (p / 'meta.json').is_file()) if root.is_dir() else []


def restore(ident, stamp, manifest, skill, authorized_paths=None):
    root = core.STATE / 'backups' / ident / stamp
    meta = core.load(root / 'meta.json', None)
    if not isinstance(meta, dict) or not isinstance(meta.get('copies'), list) or not meta['copies'] or not isinstance(meta.get('record'), dict):
        raise ValueError('invalid backup')
    allowed = {Path(core.expand(directory)).resolve() for dirs in manifest['agent_discovery'].values() for directory in dirs}
    paths, keys = set(), set()
    for item in meta['copies']:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            raise ValueError('invalid backup destination')
        path = Path(item['path'])
        if not path.is_absolute() or path.name != skill or path.parent.resolve() not in allowed or str(path) in paths:
            raise ValueError('invalid backup destination')
        paths.add(str(path))
        if item.get('kind') in ('symlink', 'junction'):
            if not isinstance(item.get('target'), str):
                raise ValueError('invalid backup link')
        else:
            key = item.get('key')
            if not isinstance(key, str) or not key.isdecimal() or key in keys or is_link(root / key):
                raise ValueError('invalid backup copy')
            keys.add(key)
    if paths != set(meta['record'].get('paths', [])) or (authorized_paths is not None and paths != set(authorized_paths)):
        raise ValueError('invalid backup record paths')
    real_paths = {str(Path(item['path']).parent.resolve() / Path(item['path']).name) for item in meta['copies'] if 'key' in item}
    if any(item.get('target') not in real_paths for item in meta['copies'] if item.get('kind') in ('symlink', 'junction')):
        raise ValueError('invalid backup link target')
    if 'lock_skill' in meta and meta['lock_skill'] != skill:
        raise ValueError('invalid backup lock skill')
    prepared = []
    swapped = []
    token = uuid.uuid4().hex
    try:
        for item in meta['copies']:
            path = Path(item['path'])
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + '.rtb-new-' + token)
            old = path.with_name(path.name + '.rtb-old-' + token)
            prepared.append((path, temporary, old))
            if item.get('kind') == 'junction':
                import _winapi
                _winapi.CreateJunction(item['target'], str(temporary))
            elif item.get('kind') == 'symlink':
                temporary.symlink_to(item['target'], target_is_directory=True)
            else:
                source = root / item['key']
                if not source.is_dir():
                    raise ValueError('backup copy missing')
                shutil.copytree(source, temporary, symlinks=True)
        for path, temporary, old in prepared:
            had_original = path.exists() or is_link(path)
            if had_original:
                path.rename(old)
            try:
                temporary.rename(path)
            except OSError:
                if had_original:
                    old.rename(path)
                raise
            swapped.append((path, old, had_original))
        if 'lock_skill' in meta:
            lock = read_lock()
            entry = meta.get('lock_entry')
            if entry is None:
                lock['skills'].pop(skill, None)
            elif isinstance(entry, dict):
                lock['skills'][skill] = entry
            else:
                raise ValueError('invalid backup lock entry')
            lock_path = core.HOME / '.agents/.skill-lock.json'
            if lock_path.exists() or entry is not None:
                core.atomic_write(lock_path, lock)
    except (OSError, ValueError):
        for path, old, had_original in reversed(swapped):
            remove(path)
            if had_original:
                old.rename(path)
        raise
    finally:
        for _, temporary, _ in prepared:
            if temporary.exists() or is_link(temporary):
                remove(temporary)
    for _, old, had_original in swapped:
        if had_original:
            try:
                remove(old)
            except OSError as error:
                warnings.warn(f'could not remove old backup {old}: {error}', RuntimeWarning)
    return meta['record']
