# 并发模型与关键契约

MoeGate 是单进程多线程服务：Flask 请求线程、后台 reconcile 线程、到期调度线程、销毁线程池会同时操作同一批 Docker 资源。下面记录各处加锁的原因，以及几条**不能随意改**的契约——这些都是排查"偶发失败"时最先要对齐的地方。

## 线程与执行器

| 角色 | 位置 | 说明 |
|------|------|------|
| 请求线程 | Flask | 创建/续期/销毁容器，全部走 `services/container/lifecycle.py` |
| reconcile 线程 | `ContainerManager.start_reconcile_worker` | 周期扫描受管容器，重建缓存与到期时间 |
| 到期调度线程 | `ContainerManager._ensure_scheduler` | 全局**只有一个**，用 `Event.wait` 等堆顶最早到期项 |
| 到期执行池 | `container_manager._expiry_executor` | 真正跑销毁回调，避免慢 Docker 调用卡住调度 |
| 取证启动池 | `lifecycle._capture_executor` | 后台拉起 tcpdump sidecar，创建接口不等它 |
| 销毁任务池 | `utils/destroy.py::_destroy_executor` | 异步销毁容器，带任务状态与去重 |
| 清理任务池 | `utils/destroy.py::_cleanup_executor` | Compose 项目网络清理 |

## 契约一：容器名额由创建入口统一消费

`check_and_reserve` 会同时占用两块资源：跨进程文件锁里的预留（`utils/quota_store.py`）和进程内的 `_pending_entries`。**释放必须由调用 `check_and_reserve` 的那一方负责**，也就是 `lifecycle.start_container` / `start_container_streaming`：

- 创建本体失败 → `manager.release_reservation(slots=slots)`（`try/except` 里）
- 容器已落盘 → `manager.consume_reservation(slots=slots)`（后半段 FRP / 取证 / preflight 用 `finally`，成败都要消费）

两边预留都带 **600 秒 TTL**。共享文件过期会清空；进程内 pending 在 `get_usage_count` / `check_and_reserve` / reconcile 时同样按 TTL 回收。否则会出现：Docker 受管容器为 0、共享配额文件已空，但本地幽灵 pending 仍报 `100/100`，只能靠重启清零。

容器登记（`register_container` / `add_container`）**不消耗名额**。历史上单容器路径靠 `add_container(consume_reservation=True)` 隐式扣减，结果跨进程预留永远没人释放，只能等 600 秒 TTL 过期——并发开考时会大面积误报"容器数超限"。现在两条路径一致。

## 契约二：端口靠"预留"互斥，且有 TTL 兜底

`utils/port_utils.py` 里 `_allocating_ports` 记录"已分配但容器尚未绑定"的端口，其他线程不会选中它们。两点约束：

- 候选的 socket 探测**放在锁外**执行。这是最慢的一步，放在锁里会把所有分配请求串行堵住。
- 预留带 600 秒 TTL。异常路径漏掉 `release_port` 时最多影响 10 分钟，不会像以前那样把端口永久占死。

探测失败的端口进 `_blocked_ports` 短期拉黑，避免在端口池较满时反复重试同一个端口。

## 契约三：到期销毁用单一调度器

几百台靶机如果每台一个 `threading.Timer`，就是几百个常驻线程。现在所有到期时间放在一个最小堆里，只留一条调度线程等堆顶（最早到期）：

- 续期、销毁、取消定时器都会让堆里的旧条目失效，采用惰性删除（弹出时校验）；
- 调度线程先 `clear()` 再算下一个到期点，接着 `Event.wait(delay)`：注册新到期项只需 `set()` 一次，不必 cancel 再新建线程，一次 compose 建 6 台也不会创建 6 个线程；
- 到期后在**线程池**里执行销毁回调，一次慢删除不会阻塞后续容器的到期处理；
- reconcile 仍会周期性兜底，即使调度线程出问题也不会漏销毁。

## 契约四：查不到占用就拒绝，不能当成 0

`ContainerManager._docker_managed_count()` 用 **-1** 表示"查不出来"（Docker 不可用、从未成功查询过且没有上次结果）。 `check_and_reserve` 遇到 -1 **直接拒绝创建**：

- 把 -1 当 0 会把配额算得极其宽松，多副本并发开考时必然超额下发；
- 查不出真实占用说明 Docker 链路已经异常，此时放行没有任何意义。

## 契约五：Docker 客户端不能在别人用时被关闭

`infra/docker.py` 的 `ensure_client()` 有两条路径：客户端存在且未到健康检查周期时**无锁**直接返回，否则进锁重建/探活。锁内 `ping()` 是一次真实 socket 往返，如果每个调用点都排队等它，32 个 worker 线程会在最热的路径上相互阻塞。

健康检查失败时，旧客户端进入退役队列**延迟 60 秒**关闭，而不是立即 `close()`——否则正在用它发请求的线程会中途失败。快路径正因为有这个宽限期，才敢直接返回无锁读到的引用。

## 其他锁的职责边界

| 锁 | 保护对象 |
|----|----------|
| `ContainerManager._containers_lock` | `_containers` 与 `_pending_entries` |
| `ContainerManager._lifecycle_lock` | `_counts` 与 `_expires_at`（必须同一把：续期会同时改两者） |
| `ContainerManager._timers_lock` | 到期堆（调度线程与注册方共用） |
| `ContainerManager._managed_count_lock` | Docker 受管容器数量的 2 秒 TTL 缓存 |
| `port_utils._port_allocation_lock` | 端口预留、拉黑集合、Docker 同步端口 |
| `tap._TAP_LOCK` | sidecar 的"清残留 → 创建"关键区（sidecar 名按靶机 id 固定，并发会撞名） |
| `quota_store._file_lock` | 跨进程配额文件 |

## 已知的取舍

- 受管容器数量有 2 秒缓存：本进程新建的部分由进程内 pending 覆盖，跨进程由配额文件锁覆盖，所以短缓存不会导致超额。
- 进程内 pending 与共享配额预留同为 600 秒 TTL：漏释放最多卡到过期，不会永久占满；根因仍应靠创建入口的 release/consume 收紧。
- 到期销毁是异步的：调度线程发现到期后交给线程池执行，不保证"到点即删"的严格时序。
- 取证 sidecar 的创建仍是串行的（同一把锁）：它保证不会出现孤儿 sidecar，但已从创建接口里挪到后台池，不影响靶机下发的响应时间。
