# 容器

创建参数单独见 [api-create.md](api-create.md)。

## 接口一览

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/containers` | 创建容器 |
| `POST` | `/api/v1/containers/stream` | 创建容器（SSE 流式） |
| `POST` | `/api/v1/containers/batch` | 提交后端批量创建任务（`count` 1–20；其余字段同单次创建） |
| `GET` | `/api/v1/containers/batch/<job_id>` | 查询批量任务进度与结果 |
| `POST` | `/api/v1/containers/batch/<job_id>/cancel` | 请求取消批量任务（当前实例结束后停止） |
| `GET` | `/api/v1/containers/orphans` | 列出无归属受管容器（管理员） |
| `DELETE` | `/api/v1/containers/orphans` | 强制异步清理孤儿靶机（管理员；可选 `delete_image` / `limit`） |
| `POST` | `/api/v1/containers/orphans/<id>/claim` | 认领孤儿靶机（scoped 只能认领给自己；管理员可指定 `owner`） |
| `GET` | `/api/v1/containers` | 容器列表 |
| `GET` | `/api/v1/containers/<id>` | 容器详情 |
| `PATCH` | `/api/v1/containers/<id>` | 重启容器 |
| `DELETE` | `/api/v1/containers/<id>` | 删除容器（异步，**HTTP 202**）；可选 `?delete_image=true` 同时清理本地镜像 |
| `GET` | `/api/v1/containers/<id>/destroy-status` | 删除任务状态 |
| `POST` | `/api/v1/containers/<id>/renew` | 续期 |
| `GET` | `/api/v1/containers/<id>/stats` | 一次性资源采样（CPU/内存/网络/磁盘/进程数，约 1 秒） |
| `GET` | `/api/v1/containers/<id>/logs` | 容器日志快照（stdout + stderr），见 [容器日志](#容器日志) |
| `GET` | `/api/v1/containers/<id>/logs/stream` | 容器日志 SSE 流式跟随（先补历史再持续推送） |

## 统一入口

自动识别单容器或 Compose 项目：

| 方法 | 路径 | 说明 |
|------|------|------|
| `PATCH` | `/api/v1/containers/restart/<id>` | 重启 |
| `DELETE` | `/api/v1/containers/destroy/<id>` | 删除（异步，**HTTP 202**）；可选 `?delete_image=true` |
| `POST` | `/api/v1/containers/renew/<id>` | 续期（按当前 `MAX_TIME` 延长，受 `MAX_RENEW_TIMES` 限制） |

## Compose 项目

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/containers/project/<id>` | 项目详情 |
| `PATCH` | `/api/v1/containers/project/<id>` | 重启项目 |
| `DELETE` | `/api/v1/containers/project/<id>` | 删除项目（异步，**HTTP 202**）；可选 `?delete_image=true` |
| `GET` | `/api/v1/containers/project/<id>/destroy-status` | 删除状态 |
| `POST` | `/api/v1/containers/project/<id>/renew` | 续期项目 |

**续期与到期时间**：创建时写入容器 labels（`moegate.expires_at`、`moegate.renew_count`）；因 Docker labels 创建后不可变，续期后的变更会写入 `ALLOWED_BASE_DIR/.moegate/lifecycle.json`，供进程重启后重建到期调度。续期时长固定为当前配置的 `MAX_TIME`（不可在续期请求中单独指定）。详见 [deploy.md](deploy.md#容器生命周期持久化)。

**资源采样**：`GET /api/v1/containers/<id>/stats` 对运行中的受管容器做一次 `docker stats` 采样（非运行态直接返回 `running: false`），返回 `cpu_percent` / `memory_usage` / `memory_percent` / `network_rx` / `network_tx` / `block_read` / `block_write` / `pids`。单次约 1 秒，**不要逐台轮询**，WebUI 只在详情弹窗按需调用。

**详情查询**：`GET /api/v1/containers/<id>`、`GET /api/v1/containers/project/<id>`、`GET /api/v1/images/detail/<ref>` 支持 `?verbose=true`，返回完整 `environment` / Docker `attrs`；默认仅返回 `environment_keys` 等摘要字段。

**删除任务状态**：`destroy-status` 返回 `status`（`pending` / `running` / `success` / `failed` / `not_found`）及时间戳字段；若请求带 `delete_image=true`，任务状态还可含 `delete_image` / `image_deleted` / `image_id` / `image_delete_error`。仅当镜像不再被其他受管容器引用时才会删除；复用开启时慎用 `delete_image`。

## 容器日志

`GET /api/v1/containers/<id>/logs` 读取**受管容器**的 stdout + stderr：

| 参数 | 默认 | 说明 |
|------|------|------|
| `tail` | `200` | 从末尾取多少行，上限 `5000` |
| `timestamps` | `false` | 是否保留 docker 时间戳前缀 |
| `since` | 空 | 只返回该 Unix 秒级时间戳之后的日志 |

```bash
curl -s -H "X-API-Key: <key>" \
  "http://localhost:8080/api/v1/containers/<container_uuid>/logs?tail=500&timestamps=true"
```

响应：`lines`（已按行拆分）、`line_count`、`truncated`、`container_name` 等。

### 流式跟随（SSE）

`GET /api/v1/containers/<id>/logs/stream` 以 SSE（`text/event-stream`）返回：先推送 `tail` 行历史，再持续推送新增日志，直到超时或客户端断开。

所有 SSE 接口（日志跟随、镜像拉取、流式创建）共享并发配额 `SSE_MAX_CONCURRENT_STREAMS`（默认 8）。超出时直接返回 **429** 并带 `Retry-After: 10`，不再占用 worker 线程。

| 参数 | 默认 | 说明 |
|------|------|------|
| `tail` | `100` | 先补多少行历史，上限 `5000` |
| `timestamps` | `false` | 是否保留 docker 时间戳前缀 |
| `max_seconds` | `300` | 最长跟随秒数，上限 `3600` |
| `max_lines` | `5000` | 本次连接最多推送行数，上限 `20000` |

```bash
curl -N -H "X-API-Key: <key>" \
  "http://localhost:8080/api/v1/containers/<container_uuid>/logs/stream?tail=200&max_seconds=600"
```

事件类型（由 `core/sse_helpers.py` 统一产出，所有 SSE 接口一致）：

| 事件 | 说明 |
|------|------|
| `log` | 一行日志，`data` 为该行文本 |
| `error` | 出错，`data` 为 `{"msg": ..., "code": ...}`；发完后服务端关闭连接 |
| `result` | 不出现在本接口（仅创建/构建类 SSE 的收尾结果） |

服务端到达 `max_seconds` / `max_lines` 时直接关闭流，不发终止事件；前端据此认为「本次跟随正常结束」，可再次连接继续跟随。`max_seconds` 由服务端本地计时强制生效——即使容器长时间没有新日志（Docker 在无新数据时不会主动检查 `until`）也会按时关闭，不会永久占用连接。超长行按 `SSE_MAX_LOG_LINE_LENGTH`（默认 2000 字符）截断并追加 `... [truncated]`。

前端实现见 `frontend/src/api/client.js` 的 `streamSSE`（构建进度、镜像拉取、日志跟随共用）。

### 共同约束

- 只服务带 `moegate.managed=true` 标签的容器，其它容器一律按不存在处理（404）
- 非 TTY 容器的 docker 日志是带 8 字节帧头的多路复用流，接口已解帧，不会返回二进制噪声；`tail` 按字节偏移定位可能落在帧中间，已做帧头校验与前向重新同步，不会吞掉行首字符
- 快照单次返回上限 512KB，超出保留**尾部**并置 `truncated: true`（调小 `tail` 或到宿主机看完整日志）
- 多容器项目里每个 service 都是独立容器，对各自容器 ID 调用即可
- 流式接口内部按 5 秒为窗口滚动续拉：快照与 follow 都用内部时间戳去重，传 `since` 不会把历史重放一遍；窗口以当前时间为基准，空闲容器也不会空转或漏读
- 日志读取属于证据访问，会写入 `moegate.audit` 审计日志（含来源 IP、request_id、路径）

## 流量取证

需 `ENABLE_TRAFFIC_CAPTURE=true`，详见 [traffic-capture.md](traffic-capture.md)。

创建容器时可用请求体参数 `traffic_capture`（`true` / `false`，不传走 `TRAFFIC_CAPTURE_DEFAULT`）决定该靶机是否抓包；Compose 可用 `traffic_capture_services` 只录部分 service。策略写入标签 `moegate.traffic_capture`，重启与 reconcile 都以标签为准。sidecar 由后台池拉起，创建响应里开启时是 `{"enabled": true, "status": "starting"}`，真实状态以本节接口为准。

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/containers/<id>/traffic` | 取证状态（`policy` / `requested` / `running` / `stopped` / `target_exists`）+ pcap 文件列表 |
| `GET` | `/api/v1/containers/<id>/traffic/summary` | pcap 摘要，支持 `?max_packets=50000&max_http=200` |
| `GET` | `/api/v1/containers/<id>/traffic/<filename>` | 下载单个 pcap（`application/vnd.tcpdump.pcap`） |
| `POST` | `/api/v1/containers/<id>/traffic/start` | 手动开启（可强制覆盖 `traffic_capture=false`，仅本次 sidecar 有效） |
| `POST` | `/api/v1/containers/<id>/traffic/stop` | 停止抓包（写入持久停止状态，reconcile 不会自动重启），已落盘文件保留 |

`summary` 的 `signals` 字段给出可复核的事实统计（工具型 UA、请求量、节奏、峰值）：`automation_user_agents`、`automation_clients`、`min_median_request_interval_ms`、`peak_requests_per_minute`。`summary["files"]` 列出参与聚合的 pcap；存在无法解析的文件时 `message` 会给出说明，而不是笼统的 `ok`。

容器销毁后 `captures.json` 仍保留「容器 ID/名称 → capture_key」映射：`traffic` 状态、`summary` 与 pcap 下载在靶机被自动销毁后依然可用（直到 `TRAFFIC_CAPTURE_RETENTION_HOURS` 到期清理）。索引丢失时会按目录名反查容器或 Compose 项目并自动补写。此时 `target_exists` 为 `false`，`running` 为 `false`。

`traffic` 与 `traffic/<filename>` 属于证据导出，GET 请求也会写入 `moegate.audit` 审计日志。

## 归属隔离

启用 `MOEGATE_NODE_SECRET` 后，上述所有接口都按 `moegate.owner` 标签过滤：列表只返回调用者自己的靶机（`data.scoped = true`），对他人靶机的详情、续期、删除、重启与取证操作一律返回 **404**。协议见 [identity.md](identity.md)。
