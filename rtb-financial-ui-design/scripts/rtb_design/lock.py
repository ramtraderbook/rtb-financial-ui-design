import json
import os
import time
from . import core


class Locked(Exception):
    pass


class Lock:
    def __enter__(self):
        path = core.STATE / 'lock'
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        self.stream = os.fdopen(fd, 'r+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.stream.seek(0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            try:
                self.stream.seek(1)
                info = json.loads(self.stream.read().decode('utf-8'))
                detail = f" (pid {info['pid']} since {info['timestamp']})"
            except (OSError, ValueError, KeyError, TypeError):
                detail = ''
            self.stream.close()
            raise Locked('another rtb-design-deps operation is running' + detail)
        try:
            self.stream.seek(1)
            self.stream.write(json.dumps({'pid': os.getpid(), 'timestamp': time.time()}).encode('utf-8'))
            self.stream.truncate()
            self.stream.flush()
        except BaseException:
            self.stream.close()
            raise
        return self

    def __exit__(self, *args):
        try:
            if os.name == 'nt':
                import msvcrt
                self.stream.seek(0)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(), fcntl.LOCK_UN)
        finally:
            self.stream.close()
