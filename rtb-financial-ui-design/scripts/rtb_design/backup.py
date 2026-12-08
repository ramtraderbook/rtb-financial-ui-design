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


def redirected_root(path):
    path = Path(os.path.abspath(path))
    home = Path(os.path.abspath(core.HOME))
    try:
        path.relative_to(home)
        stop = home.parent
    except ValueError:
        stop = path.anchor
    while path != stop and str(path) != str(stop):
        if is_link(path):
            return True
        try:
            if getattr(path.lstat(), 'st_file_attributes', 0) & 0x400:
                return True
        except FileNotFoundError:
            pass
        if path.parent == path:
            break
        path = path.parent
    return False


def validate_link_targets(paths):
    paths = [Path(p) for p in paths]
    directories = {os.path.normcase(os.path.realpath(p)) for p in paths
                   if not is_link(p) and p.is_dir()}
    for path in paths:
        if is_link(path) and os.path.normcase(os.path.realpath(path)) not in directories:
            raise ValueError('linked skill target is not a recorded directory')


def contains_nested_links(path):
    pending = [Path(path)]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                child = Path(entry.path)
                if is_link(child):
                    return True
                if entry.is_dir(follow_symlinks=False):
                    pending.append(child)
    return False


def reject_copy_links(directory, names):
    if is_link(Path(directory)) or any(is_link(Path(directory) / name) for name in names):
        raise ValueError('nested skill link; manual action required')
    return []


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


def write_lock_entry(skill, entry, defaults_only=False):
    path = core.HOME / '.agents/.skill-lock.json'
    for attempt in range(2):
        before = path.read_bytes() if path.exists() else None
        data = read_lock()
        data.setdefault('version', 3)
        data.setdefault('dismissed', {})
        if not defaults_only:
            if entry is None:
                data['skills'].pop(skill, None)
            elif isinstance(entry, dict):
                data['skills'][skill] = entry
            else:
                raise ValueError('invalid backup lock entry')
        current = path.read_bytes() if path.exists() else None
        if current != before:
            if attempt == 0:
                continue
            raise ValueError('skills lock changed during recovery')
        if before is not None and json.loads(before) == data:
            return
        if before is not None or entry is not None or defaults_only:
            core.atomic_write(path, data)
        return


def create(ident, record, skill=None):
    validate_link_targets(record.get('paths', []))
    for value in record.get('paths', []):
        path = Path(value)
        if redirected_root(path.parent):
            raise ValueError('linked discovery root; manual action required')
        if path.is_dir() and contains_nested_links(path):
            raise ValueError('nested skill link; manual action required')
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
            shutil.copytree(path, root / key, symlinks=True, ignore=reject_copy_links)
            copies.append({'key': key, 'path': str(path), 'hash': core.folder_hash(path)})
    for item in copies:
        item['discovery_root'] = str(Path(item['path']).parent)
    real_paths = {str(Path(item['path']).resolve()) for item in copies if 'key' in item}
    if any(item.get('target') not in real_paths for item in copies if 'target' in item):
        raise ValueError('linked skill target is not a recorded directory')
    meta = {'record': record, 'copies': copies}
    if skill is not None:
        try:
            lock = read_lock()
            meta['lock_entry'] = lock['skills'].get(skill)
            meta['lock_skill'] = skill
        except ValueError:
            meta['lock_unreadable'] = True
            warnings.warn('skills lock unreadable; left unchanged', RuntimeWarning)
    core.atomic_write(root / 'meta.json', meta)
    return stamp


def available(ident):
    root = core.STATE / 'backups' / ident
    return sorted(p.name for p in root.iterdir() if p.is_dir() and (p / 'meta.json').is_file()) if root.is_dir() else []


def restore(ident, stamp, manifest, skill, authorized_paths=None, result_info=None):
    root = core.STATE / 'backups' / ident / stamp
    meta = core.load(root / 'meta.json', None)
    if not isinstance(meta, dict) or not isinstance(meta.get('copies'), list) or not meta['copies'] or not isinstance(meta.get('record'), dict):
        raise ValueError('invalid backup')
    allowed = {os.path.normcase(os.path.abspath(core.expand(directory))) for dirs in manifest['agent_discovery'].values() for directory in dirs}
    paths, keys = set(), set()
    for item in meta['copies']:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            raise ValueError('invalid backup destination')
        path = Path(item['path'])
        discovery = item.get('discovery_root', str(path.parent))
        if not isinstance(discovery, str):
            raise ValueError('invalid backup destination')
        discovery = Path(discovery)
        roots = (path.parent, discovery) if is_link(path) else (path, discovery)
        if any(redirected_root(prefix) for root_path in roots for prefix in (root_path, *root_path.parents)):
            raise ValueError('invalid backup destination')
        if (not path.is_absolute() or path.name != skill
                or os.path.normcase(os.path.abspath(path.parent)) not in allowed
                or str(discovery) != str(path.parent)
                or str(path) in paths):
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
    copies = [item for item in meta['copies'] if 'key' in item]
    legacy = any(not isinstance(item.get('hash'), str) or not item['hash'].startswith('v2:') for item in copies)
    verified_revision = None
    if legacy:
        from . import staging
        commit = meta['record'].get('installed_commit')
        dep = next((d for d in manifest.get('dependencies', []) if d.get('id') == ident), None)
        if not commit or not dep:
            raise ValueError('legacy backup requires installed commit and dependency metadata')
        with staging.stage(dep, commit) as (_, _, revision_hash):
            for item in copies:
                source = root / item['key']
                if not source.is_dir() or contains_nested_links(source) or core.folder_hash(source) != revision_hash:
                    raise ValueError('legacy backup does not match installed revision')
                item['hash'] = revision_hash
        meta['record']['installed_hash'] = revision_hash
        verified_revision = commit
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
                if contains_nested_links(source):
                    raise ValueError('nested backup link; manual action required')
                shutil.copytree(source, temporary, symlinks=True, ignore=reject_copy_links)
                if not isinstance(item.get('hash'), str) or core.folder_hash(temporary) != item['hash']:
                    raise ValueError('backup copy hash mismatch')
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
        for item in meta['copies']:
            if 'key' in item and core.folder_hash(Path(item['path'])) != item['hash']:
                raise ValueError('restored backup hash mismatch')
        if meta.get('lock_unreadable'):
            warnings.warn('skills lock unreadable; left unchanged', RuntimeWarning)
        elif 'lock_skill' in meta:
            try:
                read_lock()
            except ValueError:
                warnings.warn('skills lock unreadable; left unchanged', RuntimeWarning)
            else:
                write_lock_entry(skill, meta.get('lock_entry'))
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
    if result_info is not None:
        result_info['verified_revision'] = verified_revision
    return meta['record']
