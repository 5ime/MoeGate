"""跨进程互斥的文件锁（Windows / POSIX）。"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import contextmanager
from typing import Dict, Iterator

logger = logging.getLogger(__name__)

# 同进程多线程另加 RLock：Windows 空文件 msvcrt 不可靠，且同进程多 fd 易丢更新。
_THREAD_LOCKS: Dict[str, threading.RLock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _thread_lock_for(lock_path: str) -> threading.RLock:
    resolved = os.path.abspath(lock_path)
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(resolved, threading.RLock())


def _lock_fd(lock_fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(lock_fd, 0, os.SEEK_SET)
        if os.fstat(lock_fd).st_size < 1:
            os.write(lock_fd, b"\0")
            os.lseek(lock_fd, 0, os.SEEK_SET)
        msvcrt.locking(lock_fd, msvcrt.LK_LOCK, 1)
        return
    import fcntl

    fcntl.flock(lock_fd, fcntl.LOCK_EX)


def _unlock_fd(lock_fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(lock_fd, 0, os.SEEK_SET)
        msvcrt.locking(lock_fd, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(lock_fd, fcntl.LOCK_UN)


@contextmanager
def exclusive_file_lock(lock_path: str) -> Iterator[None]:
    """对 ``lock_path`` 取独占锁；目录不存在时自动创建。"""
    os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
    with _thread_lock_for(lock_path):
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
        try:
            _lock_fd(lock_fd)
            yield
        finally:
            try:
                _unlock_fd(lock_fd)
            except Exception as exc:
                logger.warning("释放文件锁失败 (%s): %s", lock_path, exc)
            finally:
                os.close(lock_fd)
