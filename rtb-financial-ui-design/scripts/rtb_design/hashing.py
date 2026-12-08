"""Deterministic, framed hashes of complete skill trees."""
import hashlib
import os
import stat
from pathlib import Path


def folder_hash(path):
    root = Path(path)
    digest = hashlib.sha256()

    def frame(value):
        digest.update(len(value).to_bytes(8, 'big'))
        digest.update(value)

    entries = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            entries.append(Path(directory) / name)
        dirs[:] = [name for name in dirs if not getattr(Path(directory) / name, 'is_junction', lambda: False)()]
    for item in sorted(entries, key=lambda p: p.relative_to(root).as_posix()):
        mode = item.lstat().st_mode
        junction = getattr(item, 'is_junction', lambda: False)()
        if stat.S_ISLNK(mode) or junction:
            kind = b'link'
            content = os.fsencode(os.readlink(item))
        elif stat.S_ISDIR(mode):
            kind, content = b'directory', b''
        elif stat.S_ISREG(mode):
            kind, content = b'file', item.read_bytes()
        else:
            raise ValueError(f'unsupported skill entry: {item}')
        frame(item.relative_to(root).as_posix().encode('utf-8'))
        frame(kind)
        frame(b'1' if mode & 0o111 else b'0')
        frame(content)
    return 'v2:' + digest.hexdigest()
