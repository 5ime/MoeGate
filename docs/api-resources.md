# 资源接口：镜像、网络、FRP

## 镜像

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/images` | 受管镜像列表 |
| `GET` | `/api/v1/images/detail/<ref>` | 镜像详情（支持 `?verbose=true`） |
| `POST` | `/api/v1/images/pull` | 拉取镜像 |
| `POST` | `/api/v1/images/pull/stream` | 拉取镜像（SSE） |
| `DELETE` | `/api/v1/images/<ref>` | 删除镜像（`?force=true` 强制） |
| `POST` | `/api/v1/images/prune` | 清理悬空镜像 |

受管镜像由 MoeGate 在拉取/构建时登记；列表与删除仅针对已登记记录。删除时 `?force=true` 可强制删除仍被引用的镜像。

### 拉取超时

自动拉取有总时长上限 `IMAGE_PULL_TIMEOUT_SEC`（默认 `300` 秒）。仓库不可达时 Docker 客户端可能一直等待，超时后按业务错误返回，而不是让请求挂到调用方 HTTP 超时。

### SSE 流式进度

`POST /api/v1/images/pull/stream` 与容器日志跟随共用事件格式（`log` / `result` / `error`）和并发配额 `SSE_MAX_CONCURRENT_STREAMS`。

## 网络

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/networks` | 受管网络列表 |
| `GET` | `/api/v1/networks/<id>` | 网络详情 |
| `POST` | `/api/v1/networks` | 创建网络 |
| `PUT` | `/api/v1/networks/<id>` | 更新网络（离线重建） |
| `DELETE` | `/api/v1/networks/<id>` | 删除网络 |

被容器占用的网络不可更新或删除。

### 创建 / 更新参数

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | string | 网络名称（必填） |
| `subnet` | string | IPv4 CIDR（可选） |
| `gateway` | string | 网关（可选；须与 subnet 一致） |
| `driver` | string | 驱动（默认 `bridge`） |
| `internal` | bool | 内部网络（默认 `false`） |
| `attachable` | bool | 是否允许手动 attach（默认 `false`） |
| `enable_ipv6` | bool | 启用 IPv6（默认 `false`） |
| `compose_project_id` | string | 关联 Compose 项目 ID（可选） |
| `labels` | object | 额外 Docker labels（可选） |

Compose 项目的网络由平台在 `COMPOSE_MANAGED_SUBNET_POOL` 内自动分配，冲突时自动换段重试，详见 [compose.md](compose.md)。

## FRP

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/frp/proxies` | 代理列表 |
| `POST` | `/api/v1/frp/proxies` | 创建代理 |
| `GET` | `/api/v1/frp/proxies/<name>` | 代理详情 |
| `PUT` | `/api/v1/frp/proxies/<name>` | 更新代理 |
| `DELETE` | `/api/v1/frp/proxies/<name>` | 删除代理 |
| `GET` | `/api/v1/frp/config` | 完整配置 |
| `POST` | `/api/v1/frp/reload` | 热重载 |
| `GET` | `/api/v1/frp/health` | 健康检查 |
| `GET/PUT` | `/api/v1/frp/settings` | FRP 设置 |

**FRP 未启用时**：GET 类接口返回 `enabled: false` 的空数据（HTTP 200）；变更类接口（创建/更新/删除代理、reload）返回 **403**。

**健康检查**：`GET /api/v1/frp/health` 在 `overall_ok=false` 时仍返回 JSON，HTTP 状态为 **503**。

**手动创建代理**（`POST /api/v1/frp/proxies`）必填 `name`、`localPort`；可选 `type`（`tcp` / `http`，默认 `tcp`）、`localIP`（环回或 `host.docker.internal`）、`remotePort`、`customDomains`（HTTP 域名数组）。

**配置读取**：`GET /api/v1/frp/config` 返回的 TOML 已脱敏（`config_redacted: true`）。

部署与变量说明见 [frp.md](frp.md)。
