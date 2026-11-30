"""优雅关闭与信号处理"""
import logging
import signal
import sys
import threading

from config import config

logger = logging.getLogger(__name__)

_shutdown_lock = threading.Lock()
_is_shutting_down = False


def is_shutting_down() -> bool:
    return _is_shutting_down


def graceful_shutdown():
    """关闭应用并清理资源"""
    global _is_shutting_down

    with _shutdown_lock:
        if _is_shutting_down:
            logger.debug("关闭流程已在进行中，跳过重复调用")
            return
        _is_shutting_down = True

    logger.info("开始关闭...")

    try:
        from utils.container_manager import get_container_manager
        manager = get_container_manager()
        try:
            manager.stop_reconcile_worker()
        except Exception as e:
            logger.debug("停止 reconcile 线程时出现问题: %s", e)
        try:
            manager.stop_scheduler()
        except Exception as e:
            logger.debug("停止到期调度线程时出现问题: %s", e)
        try:
            manager.cancel_all_timers()
        except Exception as e:
            logger.debug("取消定时器时出现问题: %s", e)

        if not config.SHUTDOWN_DESTROY_CONTAINERS:
            logger.info(
                "SHUTDOWN_DESTROY_CONTAINERS=false，保留受管容器（仅取消到期定时器）"
            )
        else:
            container_ids = [
                cid for cid in manager.get_container_ids()
                if not manager.is_reserved_id(cid)
            ]
            logger.info("正在清理 %d 个容器...", len(container_ids))
            from concurrent.futures import ThreadPoolExecutor, as_completed

            from utils.destroy import destroy_container
            with ThreadPoolExecutor(
                max_workers=min(8, len(container_ids) or 1),
                thread_name_prefix="shutdown",
            ) as pool:
                futures = {pool.submit(destroy_container, cid): cid for cid in container_ids}
                for future in as_completed(futures, timeout=60):
                    cid = futures[future]
                    try:
                        future.result()
                    except Exception as e:
                        logger.error("清理容器 %s 失败: %s", cid, e)
    except Exception as e:
        logger.error("清理容器时发生错误: %s", e)

    # 模块级线程池与 Docker 客户端如果不显式收尾，进程会卡在
    # concurrent.futures 的 atexit join 上（尤其还有销毁任务在跑时）。
    try:
        from infra.docker import reset_client
        from services.container.lifecycle import shutdown_capture_executor
        from utils.container_manager import shutdown_expiry_executor
        from utils.destroy import shutdown_executors

        shutdown_capture_executor()
        shutdown_executors()
        shutdown_expiry_executor()
        reset_client()
    except Exception as e:
        logger.warning("关闭后台执行池时出现问题: %s", e)

    logger.info("关闭完成")

    # 日志是异步写盘的，进程退出前必须把队列里剩下的记录刷出去，
    # 否则关闭过程的最后几行（最容易用来复盘故障的那几行）会直接丢掉。
    try:
        from core.logging import flush_logging

        flush_logging()
    except Exception:
        pass


def setup_signal_handlers():
    """设置系统信号处理器"""
    def signal_handler(sig, frame):
        logger.info("收到信号 %s，开始关闭...", sig)
        graceful_shutdown()
        sys.exit(0)

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
