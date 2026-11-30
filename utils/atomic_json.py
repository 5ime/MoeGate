"""JSON 状态文件的原子落盘。

`os.replace` 只保证"要么旧文件、要么新文件"，不保证内容真的到了磁盘：断电时
可能留下一个长度对、内容全 0 的文件。lifecycle.json 丢了会让到期定时器错乱，
captures.json 丢了会让已销毁靶机的 pcap 变成无从归属的孤儿文件——两者都需要 fsync。

另外并发写入时 `x.json.tmp` 是同一个文件名，两个进程/线程会互相截断，这里用
带 pid + 线程 id + 随机后缀的临时文件，避免这种"看起来原子其实不是"的写入。
"""
import json
import logging
import os
import threading
import uuid
from typing import Any

logger = logging.getLogger(__name__)

_fsync_supported = True


def _fsync_dir(directory: str) -> None:
    """把目录项也刷下去（POSIX 才有意义；Windows 不支持打开目录）。"""
    if os.name != "posix":
        return
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_json_atomic(path: str, payload: Any, *, indent: int = 2) -> None:
    """原子写入 JSON：临时文件 → fsync → replace → fsync 目录。"""
    global _fsync_supported
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=indent)
            handle.write("\n")
            handle.flush()
            if _fsync_supported:
                try:
                    os.fsync(handle.fileno())
                except (OSError, ValueError) as exc:
                    # 某些文件系统（网络盘、部分容器 overlay）不支持 fsync，
                    # 降级为只 replace，并只警告一次
                    _fsync_supported = False
                    logger.warning("文件系统不支持 fsync，状态文件将退化为非持久写入: %s", exc)
        os.replace(tmp_path, path)
        _fsync_dir(directory)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
