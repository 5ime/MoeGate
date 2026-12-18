# 系统

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/status` | 服务器状态（负载、磁盘、Docker、**受管**容器计数、uptime、WebUI 构建信息） |
| `POST` | `/api/v1/alerts/test` | 测试告警 |
| `GET` | `/api/v1/audit/events` | 查询最近审计事件（需配置 `AUDIT_LOG_FILE`；`limit` / `q`） |
| `GET/PUT` | `/api/v1/settings/alerts/webhook` | Webhook 设置 |
| `GET/PUT` | `/api/v1/settings/image-source` | 镜像源设置 |
| `GET/PUT` | `/api/v1/settings/networking` | 网络地址池设置 |
| `GET/PUT` | `/api/v1/settings/webui` | WebUI 设置 |
| `GET/PUT` | `/api/v1/settings/access-control` | API Key 调用方 IP 白名单（不影响 WebUI） |
| `GET/PUT` | `/api/v1/settings/container-defaults` | 容器默认配置（默认运行时长、端口范围、资源限制） |
| `GET/PUT` | `/api/v1/settings/traffic-capture` | 流量取证设置 |
| `GET/PUT` | `/api/v1/settings/compose-policy` | Compose 策略 |
| `GET/PUT` | `/api/v1/settings/security-limits` | 限流与会话有效期 |
| `GET` | `/api/v1/settings/export` | 导出可迁移配置（不含任何凭证） |
| `POST` | `/api/v1/settings/import` | 导入配置（按段落独立校验，未知段落忽略） |
| `GET/POST` | `/api/v1/registries` | 私有仓库列表 / 添加 |
| `GET/PUT/DELETE` | `/api/v1/registries/<id>` | 私有仓库详情 / 更新 / 删除 |

## 运行时设置

上表中的 `settings/*` 与 `frp/settings` 均可 GET 查询、PUT 修改。

默认 `RUNTIME_STORE_PERSIST=true`：变更写入 `ALLOWED_BASE_DIR/.moegate/runtime_settings.json`，**进程重启后仍生效**。设为 `false` 则仅当前进程有效。成功响应的 `msg` 会标注「已持久化」或「仅当前进程生效」。

## 设置接口请求体

| 接口 | 方法 | 字段 |
|------|------|------|
| `/api/v1/settings/image-source` | PUT | **可选** `image_source`（string，空字符串清除前缀）、`allow_build_image_reuse`（bool，同名 tag 是否复用已构建镜像；默认 true）；至少提供一个字段 |
| `/api/v1/settings/webui` | PUT | **必填** `api_base`（string）、`poll_interval_sec`（int）；**可选** `max_containers`、`max_renew_times`（受 `LOCK_RUNTIME_QUOTA_TO_BOOT` 约束） |
| `/api/v1/settings/networking` | PUT | `compose_managed_subnet_pool`（string）、`compose_managed_subnet_prefix`（int） |
| `/api/v1/settings/alerts/webhook` | PUT | **可选** `webhook_url`（string，空字符串关闭）、`webhook_timeout`（int，秒）、`enabled_categories`（string 数组：`container_health` / `system_resource` / `container_lifecycle`） |
| `/api/v1/settings/access-control` | PUT | **必填** `allowed_ips`（string 数组；空数组表示不限制；经 X-API-Key 保存且非空时必须包含当前调用方 IP；WebUI 会话保存不强制） |
| `/api/v1/settings/container-defaults` | PUT | **可选** `max_time`（int，1-604800 秒）、`min_port` / `max_port`（int，1024-65535 且 min < max）、`memory_limit`（string，如 `512m` / `2g`）、`cpu_limit`（number，`null` 表示不限制）、`cpu_shares`（int，≥0）；只影响之后新建的容器 |
| `/api/v1/settings/traffic-capture` | PUT | **可选** `enabled`、`default_capture`（bool）、`retention_hours` / `quota_mb`（int，≥0）、`rotate_mb` / `max_files`（int，>0）、`filter`（string）；启用前须已配置 `TRAFFIC_CAPTURE_VOLUME` 或 `TRAFFIC_CAPTURE_HOST_DIR` |
| `/api/v1/settings/compose-policy` | PUT | **可选** `policy`（`ctf`\|`strict`）、`unsupported`（`warn`\|`error`）、`dependency_wait_sec`（0-300，按 `depends_on` 等 running；0 关闭） |
| `/api/v1/settings/security-limits` | PUT | **可选** `rate_limit_per_min`（1-6000）、`auth_failure_limit_per_min`（1-6000）、`session_ttl_sec`（60-2592000）；全局限流按相对基线 60 等比缩放各接口限额 |
| `/api/v1/frp/settings` | PUT | 见 [frp.md](frp.md#3-moegate-配置)（不含 `FRP_LOCAL_IP`） |

`GET /api/v1/settings/container-defaults` 返回当前生效的容器默认值（`max_time`、`min_port`、`max_port`、`memory_limit`、`cpu_limit`、`cpu_shares`）；PUT 提交后写入运行态设置，**只影响之后新建的容器**，已在运行的容器不会重建。

## 配置导出 / 导入

`GET /settings/export` 返回 `schema`（当前为 `2`）/ `exported_at` 与下列段落：`container_defaults`、`webui`、`networking`、`image_source`（含 `allow_build_image_reuse`）、`alerts`、`access_control`、`traffic_capture`、`compose_policy`、`security_limits`、`frp`。`alerts` 含超时、是否已配置、启用类别；`frp` 含 `admin_password_set` 但不含明文密码；**webhook URL、仓库密码、API Key、FRP 管理密码明文都不在导出范围内**。

`POST /settings/import` 接受同样结构（也兼容旧版 `schema: 1` 缺段文件），逐段校验并应用，某段非法只影响该段，响应 `data.applied` / `data.errors` 说明结果；导入 FRP 时忽略空的 `admin_password`，不会清空节点上已有密码。经 X-API-Key 导入时访问白名单仍要求包含当前调用方 IP，经 WebUI 会话导入则不强制（白名单本就不约束 WebUI）。

## 私有仓库

凭证持久化到 `ALLOWED_BASE_DIR/.moegate/docker_registries.json`（重启后仍生效）。列表/详情响应**不返回明文密码**，仅含 `password_set` / `password_masked`。

| 方法 | 路径 | 字段 |
|------|------|------|
| `POST` | `/api/v1/registries` | **必填** `address`；可选 `name`、`username`、`password`、`namespace`、`remark` |
| `PUT` | `/api/v1/registries/<id>` | 同上字段均可选；`password` 留空表示保留原密码；`password_clear=true` 清空密码 |

拉取镜像时，若镜像引用的 registry host 匹配已配置仓库地址，会自动附带登录凭证。

## 告警

配置 `ALERT_WEBHOOK_URL` 后，可通过 `POST /api/v1/alerts/test` 发送测试消息。飞书机器人 webhook（`/open-apis/bot/v2/hook/...`）会自动使用 interactive 卡片格式，失败时降级为 text。通用 webhook 收到 JSON：`{event_type, service, payload}`。

事件按类别过滤：`container_health`（`container.unhealthy`）、`system_resource`（`system.disk_high`）、`container_lifecycle`（`container.created` / `container.destroyed`）。默认启用前两类；可在设置页勾选或配置 `ALERT_ENABLED_CATEGORIES`。关闭全部类别后只保留手动测试。事件在后台队列发送，不会阻塞创建/删除接口；同类事件按 key 冷却（容器异常 30 分钟、磁盘阈值 1 小时）。通用 webhook JSON 额外带 `category` 字段。

## 状态示例

`GET /api/v1/status` 返回示例（节选）。`containers_*` / `standalone_containers` / `compose_containers` 均仅统计带 `moegate.managed=true` 的容器，不含宿主机其它 Docker 容器。

```json
{
  "code": 200,
  "data": {
    "app_version": "0.5.0",
    "system": "Debian 12",
    "docker_version": "29.6.2",
    "containers_total": 4,
    "containers_running": 3,
    "standalone_containers": 2,
    "compose_containers": 1,
    "uptime_seconds": 3610,
    "webui_build": { "version": "0.5.0", "built_at": "2026-11-29T13:43:44.032Z" }
  }
}
```

`webui_build` 在 `ENABLE_WEBUI=false` 或静态目录缺少 `.moegate-build.json` 时为 `null`，可用于排查「镜像已更新但页面仍是旧版」。
