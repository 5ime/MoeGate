# 创建参数

`POST /api/v1/containers` 的请求体字段。

| 字段 | 类型 | 说明 |
|------|------|------|
| `path` | string | Dockerfile / docker-compose.yaml 所在目录（须在 `ALLOWED_BASE_DIR` 内）；目录内按 `docker-compose.yaml` → `docker-compose.yml` → `Dockerfile` 优先级解析 |
| `image` | string | 镜像名称（与 `path` 二选一） |
| `source` / `source_type` | string | 显式指定 `path` 或 `image`（可选） |
| `command` | string / array | 镜像模式下的启动命令（可选） |
| `env` | object | 全局环境变量，键值均为字符串（受 `MAX_CONTAINER_ENV_KEYS` / `MAX_CONTAINER_ENV_VALUE_LEN` 限制） |
| `max_time` | int | 最大运行时长（秒，不超过 `MAX_TIME`；省略时使用 `MAX_TIME`） |
| `uid` | string | 自定义容器 UUID v4（可选；默认自动生成） |
| `tag` | string | Dockerfile 构建镜像 tag（可选）；同名已存在且允许复用时跳过重建。Compose 未写 `image:` 时的派生规则见 [compose.md](compose.md) |
| `network` | string | 加入指定**受管**网络（可选） |
| `port_mappings` | string / array | 固定端口映射，如 `"8080:80,8443:443"` 或 `["8080:80"]`；支持 `host:container/protocol`（`tcp`/`udp`）；host 端口须在 `MIN_PORT`–`MAX_PORT` 内 |
| `min_port` / `max_port` | int | 随机端口分配子范围（会被 clamp 到 `MIN_PORT`–`MAX_PORT`；与 `port_mappings` 互斥） |
| `resource_limits` | object | 资源限制：`memory_limit`、`cpu_limit`、`cpu_shares`（可选） |
| `memory_limit` / `mem_limit` | string | 也可在顶层传入（与 `resource_limits` 等效） |
| `cpu_limit` | float | 也可在顶层传入 |
| `cpu_shares` | int | 也可在顶层传入 |
| `traffic_capture` | bool | 该靶机是否开启流量取证（共享 netns 的 tcpdump sidecar）；不传走 `TRAFFIC_CAPTURE_DEFAULT`，`true` 而平台未开 `ENABLE_TRAFFIC_CAPTURE` 时直接 400。Compose 未指定 `traffic_capture_services` 时对**每个 service** 各起 sidecar。详见 [traffic-capture.md](traffic-capture.md) |
| `traffic_capture_services` | string[] / string | **仅 Compose**：只录列出的 service（如 `["web"]` 或 `"web,api"`）；其余 service 显式不抓。未知名 / 与 `traffic_capture:false` 同传 / 非 Compose → 400 |

## 端口映射规则

- `port_mappings` 与 `min_port` / `max_port` **只能二选一**
- **多 service Compose** 项目会忽略 API 传入的 `port_mappings`，各 service 端口由 compose 文件中的 `ports` 定义并由 MoeGate 自动分配

## FLAG 注入

`env` 的注入规则详见 [compose.md](compose.md#三种-flag-模式)：

- **模式 1 — 镜像 / Dockerfile / 单 service Compose**：完整透传，例如 `{"FLAG": "flag{...}"}` 一定进入容器
- **模式 2 — 多 service 各自独立 flag**：用自定义槽位 `{"DEDECMS_FLAG": "f1", "XINHU_FLAG": "f2"}`，各 service 只拿到自己引用的那个变量，不跨服务泄漏
- **模式 3 — 多 service 共用一个 flag（默认）**：`{"FLAG": "flag{...}"}` 注入**所有** service，无需 compose 逐个声明 `${FLAG}`；未下发时引用 `${FLAG}` 的 service 各自生成随机值，响应 `data` 的 `compose_warnings` 会给出提示

## 创建响应

- **`connection`**（稳定契约）：每个容器对象上的连接摘要，供平台直接拼选手入口，不必再拼 `ports` / `frp_proxy_configs`。字段：
  - `ports`：`[{container_port, host_port, protocol}, ...]`（按 protocol / 端口排序）
  - `expires_at`：到期 Unix 秒；无到期记录时为 `null`
  - `frp`：`[{name, type, access, remote_port, domains}, ...]`；`access` 为 HTTP 域名 URL 或 `server:remotePort`
  - 若为 Compose service，额外含 `compose_service` / `compose_project_id`
- **`compose_warnings`**：Compose 项目成功时可能出现的字符串数组。YAML 含永久不支持字段时给出策略提示（`COMPOSE_UNSUPPORTED=warn`），多容器项目未下发 `FLAG` 时给出 flag 提示。
- **`lint_warnings`**：从题目目录（Dockerfile / Compose）创建时可能出现。静态检查发现的常见配置陷阱（`sed` 转义分隔符、`ENTRYPOINT` 指向未 `chmod +x` 的脚本、Compose 绝对路径挂载缺失）。**只提示不阻断**，靶机照常创建。
- **`traffic_capture`**：该容器开启取证时为 `{"enabled": true, "status": "starting"}`——sidecar 由后台拉起，真实运行状态查 `/containers/<id>/traffic`。未开启（含 Compose 未入选的 service）为 `{"enabled": false}`。
- 多 service 项目成功时 `data` 为容器信息数组；单容器/单 service 时为对象。详情接口同样返回 `connection`。

## 示例

```bash
# 状态
curl -s http://localhost:8080/api/v1/status -H "X-API-Key: <key>"

# 从 Dockerfile 创建
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path": "/var/containers/my-app", "max_time": 1800}'

# 从 Compose 创建，并注入全局环境变量
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path": "/var/containers/ctf-lab", "max_time": 3600, "env": {"DEDE_FLAG": "flag{custom}"}}'

# 从镜像创建
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"image": "nginx:latest", "max_time": 3600}'

# 创建并开启流量取证（多容器项目默认每个 service 各起 sidecar）
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path": "/var/containers/ssrf/docker", "max_time": 3600, "env": {"FLAG": "flag{xxx}"}, "traffic_capture": true}'

# 只录 Compose 中的 web service
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path": "/var/containers/web-cluster", "traffic_capture": true, "traffic_capture_services": ["web"]}'

# 查看取证状态与 pcap 列表
curl -s -H "X-API-Key: <key>" \
  http://localhost:8080/api/v1/containers/<container_uuid>/traffic

# 拉取镜像
curl -s -X POST http://localhost:8080/api/v1/images/pull \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"image": "nginx:latest"}'

# 创建网络
curl -s -X POST http://localhost:8080/api/v1/networks \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"name": "lab-net", "subnet": "172.28.0.0/16", "gateway": "172.28.0.1"}'
```
