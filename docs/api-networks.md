# 网络

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/networks` | 受管网络列表 |
| `GET` | `/api/v1/networks/<id>` | 网络详情 |
| `POST` | `/api/v1/networks` | 创建网络 |
| `PUT` | `/api/v1/networks/<id>` | 更新网络（离线重建） |
| `DELETE` | `/api/v1/networks/<id>` | 删除网络 |

被容器占用的网络不可更新或删除。

## 创建 / 更新参数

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
