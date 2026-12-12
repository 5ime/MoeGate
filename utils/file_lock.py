"""跨进程互斥的文件锁（Windows / POSIX）。"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Iterator

logger = logging.getLogger(__name__)


@contextmanager
def exclusive_file_lock(lock_path: str) -> Iterator[None]:
    """对 ``lock_path`` 取独占锁；目录不存在时自动创建。"""
    directory = os.path.dirname(lock_path) or "."
    os.makedirs(directory, exist_ok=True)
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock_fd, msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock_fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        except Exception as exc:
            logger.warning("释放文件锁失败 (%s): %s", lock_path, exc)
        finally:
            os.close(lock_fd)
