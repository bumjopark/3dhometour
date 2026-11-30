"""Run an app-owned build while its parent holds stdin open (Linux)."""
import ctypes
import fcntl
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time


def supervise(lock_path, command):
    # Inherit orphaned grandchildren so a canceled build leaves no zombie processes.
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), 'Cannot supervise build descendants')
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)

    def disconnected(timeout):
        ready, _, _ = select.select([0], [], [], timeout)
        return stopping or (ready and not os.read(0, 1))

    with Path(lock_path).open('a') as lock:
        while True:
            if disconnected(0):
                return 1
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if disconnected(.1):
                    return 1
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            while child.poll() is None and not disconnected(.1):
                pass
        finally:
            for sig, grace in ((signal.SIGTERM, 1), (signal.SIGKILL, 4)):
                try:
                    os.killpg(child.pid, sig)
                except ProcessLookupError:
                    break
                deadline = time.monotonic() + grace
                while time.monotonic() < deadline:
                    child.poll()
                    if child.returncode is not None:
                        try:
                            pid, _ = os.waitpid(-1, os.WNOHANG)
                        except ChildProcessError:
                            return child.returncode
                        if pid:
                            continue
                    time.sleep(.03)
            child.wait()
            while True:
                try:
                    os.waitpid(-1, 0)
                except ChildProcessError:
                    break
        return child.returncode


if __name__ == '__main__':
    sys.exit(supervise(sys.argv[1], sys.argv[2:]))
