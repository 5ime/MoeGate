# 并发模型与关键契约

MoeGate 是单进程多线程服务：Flask 请求线程、后台 reconcile、到期调度、销毁线程池会同时操作同一批 Docker 资源。下列契约排查「偶发失败」时优先对齐。

## 线程与执行器

| 角色 | 位置 | 说明 |
|------|------|------|
| 请求线程 | Flask | 创建/续期/销毁走 `lifecycle.py` |
| reconcile | `ContainerManager.start_reconcile_worker` | 周期重建缓存与到期时间 |
| 到期调度 | `ContainerManager._ensure_scheduler` | 全局一条，等堆顶最早到期项 |
| 到期执行池 | `_expiry_executor` | 慢 Docker 删除不堵调度 |
| 取证启动池 | `lifecycle._capture_executor` | 后台拉 sidecar |
| 销毁/清理池 | `utils/destroy.py` | 异步销毁与 Compose 网络清理 |

**运行形态**：`gunicorn -w 1 -k gthread`（镜像已如此）；API 跑 Linux（Docker/WSL）。多副本才需共享 `ALLOWED_BASE_DIR` + `ENABLE_SHARED_QUOTA`。不做 pending↔Docker 持续对账。

## 契约一：名额由创建入口统一收尾

`check_and_reserve` 同时占共享文件预留与进程内 `_pending_entries`，由 `lifecycle` 收尾：

1. 入口先 `reap_stale_thread_reservations`（线程复用清残留）
2. 失败 / SSE 落盘前断开 → `release`（只删预留，不抬 `managed_floor`）
3. 落盘即 `consume`（先于 FRP/取证；共享侧短抬 floor，且按 `max(floor, baseline)+slots` 累加）
4. 共享层已占 Docker 名额时，本地门闩只看本进程缓存+pending

600s TTL 仅兜底。共享文件在 `ALLOWED_BASE_DIR/.moegate/`。登记容器不扣名额。

## 契约二：端口预留 + TTL

`_allocating_ports` 互斥「已分配未绑定」端口；socket 探测放锁外；600s TTL 兜底泄漏；探测失败进 `_blocked_ports` 短拉黑。

## 契约三：单一到期调度器

到期时间进最小堆，一条调度线程 `Event.wait` 堆顶；惰性删除失效项；真正销毁进线程池。reconcile 周期兜底。

## 契约四：Docker 占用未知则拒绝

`_docker_managed_count()` 返回 **-1** 表示查不出；`check_and_reserve` 直接拒绝，绝不当 0。

## 契约五：Docker 客户端延迟关闭

`ensure_client()` 健康期内无锁快路径；失败旧客户端延迟 60s 关闭，避免正在用的线程中途失败。

## 锁边界

| 锁 | 保护对象 |
|----|----------|
| `_containers_lock` | `_containers` / `_pending_entries` |
| `_lifecycle_lock` | `_counts` 与 `_expires_at` |
| `_timers_lock` | 到期堆 |
| `_managed_count_lock` | Docker 计数 2s 缓存 |
| `port_utils._port_allocation_lock` | 端口预留/拉黑 |
| `tap._TAP_LOCK` | sidecar 清残留→创建 |
| `exclusive_file_lock` | 跨进程配额文件（同进程另有 RLock） |

## 取舍

- Docker 计数 2s 缓存：本进程靠 pending，跨进程靠共享文件+floor
- 到期销毁异步，不保证到点即删
- sidecar 创建串行（防撞名），已挪出创建热路径
- 高压回归：`tests/test_quota_concurrency.py`
