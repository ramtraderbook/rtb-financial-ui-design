import json
import os
import sys
import time
from pathlib import Path

path = Path(sys.argv[1])
path.parent.mkdir(parents=True, exist_ok=True)
with path.open('a+b') as stream:
    if os.name == 'nt':
        import msvcrt
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    stream.seek(0)
    stream.truncate()
    stream.write(b' ' + json.dumps({'pid': os.getpid(), 'timestamp': time.time()}).encode())
    stream.flush()
    print('ready', flush=True)
    time.sleep(60)
