# 功能清单

按「能力 → 后端实现 → 对外接口 → WebUI 入口」整理当前版本（0.5.2）已实现的功能，便于评估改动影响面。带「测试」列的模块在 `tests/` 下有对应用例。

## 1. 容器与编排

| 能力 | 实现 | 接口 / 入口 | WebUI |
|------|------|-------------|-------|
| Dockerfile 构建启动 | `services/container/builder.py`、`single_container.py` | `POST /containers` | 创建 → 目录选择 |
| 构建镜像复用开关 | `image_workflow.py`、`ALLOW_BUILD_IMAGE_REUSE` | `GET/PUT /settings/image-source` | 配置 → 镜像源 |
| 镜像直接启动 | `services/container/image_workflow.py` | `POST /containers`（`image`） | 创建 → 镜像 |
| Compose 单/多 service | `compose.py`、`port_manager.py` | `POST /containers`；无 `image:` 时 `{leaf}-{service}-{hash}` | 创建 → 目录选择 |
| Compose 变量替换 | `compose_env.py` | `${VAR}` 解析，三种 FLAG 模式 | 创建 → 环境变量 |
| Compose 策略校验 | `compose_policy.py` | `COMPOSE_POLICY=ctf/strict` | 配置 → Compose |
| Compose 依赖就绪等待 | `compose.py`（`COMPOSE_DEPENDENCY_WAIT_SEC`） | 按 `depends_on` 启动后等 running；超时仅警告 | 配置 → Compose |
| 受管子网分配 | `network_pool.py` | `COMPOSE_MANAGED_SUBNET_POOL/PREFIX` | 配置 → 网络地址池 |
| 资源限制 | `container_create.py` | `resource_limits` / 顶层字段 | 创建 → 资源 |
| 端口分配 | `port_manager.py`、`utils/port_utils.py` | `port_mappings` 或 `min_port/max_port` | 创建 → 端口 |
| 入网 | `network.py` | `network` 字段 | 创建 → 网络 |
| 重启 | `operations.py` | `PATCH /containers/restart/<id>` | 容器卡片 |
| 续期 | `lifecycle.py` | `POST /containers/renew/<id>` | 容器卡片 |
| 异步删除 + 状态 | `utils/destroy.py` | `DELETE /containers/destroy/<id>`、`destroy-status` | 容器卡片 |
| 删除时清理镜像 | `utils/image_registry.py` | `?delete_image=true` | 删除确认勾选 |
| 到期自动销毁 | `utils/container_manager.py` | `EXPIRE_RECONCILE_INTERVAL_SEC` | — |
| 生命周期持久化 | `utils/lifecycle_store.py` | `.moegate/lifecycle.json` | — |
| 多实例配额协调 | `utils/quota_store.py` | `ENABLE_SHARED_QUOTA` | — |
| 容器详情 | `info.py` | `GET /containers/<id>?verbose=true` | 详情弹窗 |
| 资源采样（CPU/内存/IO） | `info.py` | `GET /containers/<id>/stats` | 详情弹窗（按需） |
| 批量创建 | `batch.py` 后端任务 | `POST /containers/batch`、任务查询/取消 | 创建页「批量创建」 |
| 孤儿靶机治理 | `orphans.py`、`ownership_store.py` | `/containers/orphans` 列表/清理/认领 | — |
| 项目详情 | `info.py` | `GET /containers/project/<id>` | 项目详情 |
| 创建「连接摘要」 | `connection_summary.py` | 创建 / 详情响应字段 `connection` | — |
| 创建链路统一回收 | `container_create.py`（`launch_container`） | — | — |
| 题目预检 | `utils/dockerfile_lint.py` | 响应字段 `lint_warnings` | 创建结果提示 |
| 靶机健康告警 | `utils/container_manager.py`、`utils/notify.py` | Webhook 事件 `container.unhealthy` | — |
| 调用者身份 | `middleware/identity.py` | `X-MoeGate-*` 签名头、`MOEGATE_NODE_SECRET` | — |
| 归属隔离 | `info.py`、`operations.py`、`tap.py` | 越权统一 404 | 列表只含自己的靶机 |

## 2. 日志与取证

| 能力 | 实现 | 接口 | WebUI |
|------|------|------|-------|
| 日志快照（解多路复用帧） | `services/container/logs.py` | `GET /containers/<id>/logs` | 容器卡片「日志」 |
| SSE 实时跟随 | `logs.py` + `core/sse_helpers.py` | `GET /containers/<id>/logs/stream` | 日志面板「跟随」 |
| SSE 并发配额 | `core/sse_helpers.py` | `SSE_MAX_CONCURRENT_STREAMS`，超限 429 | — |
| 证据访问审计 | `core/logging.py` | 写入 `moegate.audit` | — |
| 审计事件查询 | `audit_query.py` | `GET /audit/events`（需 `AUDIT_LOG_FILE`） | — |
| 流量抓包 sidecar | `services/container/tap.py` | 创建参数 `traffic_capture` / `traffic_capture_services` | 创建 → 流量取证 |
| 取证状态 / pcap 列表 | `tap.py` | `GET /containers/<id>/traffic` | 取证面板 |
| pcap 摘要与信号 | `utils/pcap_summary.py` | `GET /containers/<id>/traffic/summary` | 取证面板 |
| pcap 下载 | `tap.py` | `GET /containers/<id>/traffic/<file>` | 取证面板 |
| 启停抓包 | `tap.py` | `POST .../traffic/start|stop` | 取证面板 |
| 抓包配额 / 轮转 / 保留 | `utils/capture_store.py` | `TRAFFIC_CAPTURE_*` | — |
| 销毁后证据保留 | `captures.json` 映射 | 同上，`target_exists=false` | 取证面板 |

## 3. 镜像、网络、FRP、仓库

| 能力 | 实现 | 接口 | WebUI |
|------|------|------|-------|
| 受管镜像登记 | `utils/image_registry.py` | 拉取/构建时自动登记 | — |
| 镜像列表 / 详情 | `services/image.py` | `GET /images`、`/images/detail/<ref>` | 镜像页 |
| 拉取（SSE） | `image_workflow.py` | `POST /images/pull[/stream]` | 镜像页 |
| 删除 / 清理悬空 | `image.py` | `DELETE /images/<ref>?force=true`、`POST /images/prune` | 镜像页 |
| 受管网络 CRUD | `services/network.py` | `/networks` | 网络页 |
| 网络占用保护 | `network.py` | 被容器占用时拒绝改动 | 网络页提示 |
| FRP 代理 CRUD | `services/frp/proxy_manager.py` | `/frp/proxies` | FRP 页 |
| 容器创建自动注册 | `services/frp/event_handler.py` | `container.created` 事件 | — |
| 配置查看（脱敏）/ 热重载 | `services/frp/config_document.py` | `GET /frp/config`、`POST /frp/reload` | FRP 页 |
| 健康检查 | `services/frp/utils.py` | `GET /frp/health` | FRP 页 |
| FRP 运行态设置 | `utils/frp_settings.py` | `GET/PUT /frp/settings` | FRP 偏好 |
| 私有仓库 CRUD | `services/registry.py`、`utils/docker_registry_store.py` | `/registries` | 镜像源弹窗 |
| 拉取自动鉴权 | `image_workflow.py` | 按 registry host 匹配 | — |

## 4. 系统、配置与运维

| 能力 | 实现 | 接口 | WebUI |
|------|------|------|-------|
| 主机状态 | `utils/alerts.py`、`routes/system_status.py` | `GET /status`（含 uptime / 构建信息） | 概况页 |
| Prometheus 指标 | `core/metrics.py` | `GET /metrics`、`GET /api/v1/metrics`（含创建/销毁耗时、SSE、FRP、抓包、孤儿等） | 概况页 |
| 探活 | `app.py` | `GET /healthz` | 顶栏状态 |
| 告警测试 | `utils/alerts.py` | `POST /alerts/test` | 配置页 |
| 事件告警 | `utils/notify.py`、`utils/alert_categories.py` | 按类别推 Webhook（靶机异常 / 系统资源 / 生命周期） | 配置页 |
| Webhook 配置 | `utils/system_alert_settings.py`、`utils/alert_categories.py` | `GET/PUT /settings/alerts/webhook`（含推送类别） | 配置页 |
| 镜像源前缀 | `utils/system_settings.py` | `GET/PUT /settings/image-source` | 镜像源弹窗 |
| 网络地址池 | `system_settings.py` | `GET/PUT /settings/networking` | 配置页 |
| WebUI / 配额 | `system_settings.py` | `GET/PUT /settings/webui` | 配置页 / 创建偏好 |
| 访问控制白名单 | `system_settings.py` | `GET/PUT /settings/access-control` | 配置页 |
| 容器默认值 | `system_settings.py` | `GET/PUT /settings/container-defaults` | 配置页 |
| 配置导出/导入 | `services/runtime_settings.py` | `GET /settings/export`、`POST /settings/import`（含取证 / Compose / 限流 / FRP） | 配置页「导出/导入」 |
| 运行态持久化 | `services/runtime_store.py` | `.moegate/runtime_settings.json` | 保存提示 |
| 构建目录浏览 | `utils/path_browser.py` | `GET /paths` | 创建页 |
| 静态资源预压缩 | `utils/static_cache.py` + `vite.config.js` | `.br`/`.gz` + `immutable` 缓存 | — |
| 优雅关闭 | `core/shutdown.py` | SIGTERM/SIGINT | — |

## 5. 认证与安全

| 能力 | 实现 | 接口 | WebUI |
|------|------|------|-------|
| API Key Header | `middleware/auth.py` | `X-API-Key` | — |
| Cookie Session | `middleware/session.py` | `POST /auth/login`、`GET /auth/session` | 登录页 |
| 一次性登录票 | `middleware/login_ticket.py` | `POST /auth/login-ticket`、`/auth/exchange-ticket` | URL 自动登录；配置页「会话安全」可签发 |
| CSRF | `middleware/csrf.py` | `X-CSRF-Token` | client 自动附带 |
| 会话吊销 | `routes/auth.py` | `logout` / `logout-all` / `DELETE /auth/session` | 配置页 |
| 轮换 API Key | `config/credentials.py` | `POST /auth/change-password` | 设置弹窗 |
| 首次启动凭证 | `config/credentials.py` | `credentials.json` | 登录提示 |
| 登录失败限流 | `middleware/auth_guard.py` | `AUTH_FAILURE_LIMIT_PER_MIN` | — |
| 通用限流 | `middleware/rate_limit.py` | `RATE_LIMIT_PER_MIN` | — |
| IP 白名单 | `middleware/ip.py` | `API_ALLOWED_IPS`（仅 X-API-Key，不拦 WebUI） | 配置页 |
| WebUI Basic 认证 | `middleware/webui_auth.py` | `WEBUI_BASIC_AUTH_*` | 浏览器原生弹窗 |
| 代理头信任 | `middleware/ip.py` | `TRUST_PROXY_HEADERS` + `TRUSTED_PROXY_IPS` | — |
| 静态路径安全 | `app.py` | 扩展名白名单 + `safe_join` | — |
| 安全响应头 | `app.py` | CSP / nosniff / SAMEORIGIN | — |
| 请求 ID | `app.py` | `X-Request-Id` | — |
| 访问 / 审计日志 | `core/logging.py` | `LOG_FORMAT=json`、`AUDIT_LOG_FILE` | — |

## 6. WebUI 页面

跨页面设置只保留「配置」页一个入口：容器、镜像、网络、概况页不再重复提供「偏好设置」。FRP 参数属于该领域自身配置，仍留在 FRP 页。

| 页面 | 主要能力 |
|------|----------|
| 容器 | 统计卡片、到期预警、搜索排序、项目折叠、详情（含资源占用）、日志、取证、重启/续期/删除 |
| 创建 | 目录/镜像来源、路径浏览、环境变量、端口与资源、Compose 预览、SSE 构建进度、批量创建 |
| 镜像 | 受管镜像列表、拉取进度、详情、删除、清理悬空 |
| 网络 | 列表、创建/编辑、详情、容器占用 |
| FRP | 开关、健康状态、代理 CRUD、配置查看、热重载、偏好 |
| 系统 | 负载/磁盘/Docker、资源趋势、容器计数、Prometheus 指标复制 |
| 配置 | 容器默认值/配额、流量取证、Compose 策略与限流、WebUI 与接入信息、告警白名单、会话安全（含一键登录票）、配置导出/导入 |

## 7. 测试与工具链

- 后端：`tests/` 覆盖路由、权限、Compose、取证、日志、并发与回归修复；`tests/conftest.py` 自带最小运行环境，不依赖真实 `.env`。
- 前端：`frontend/src/utils/*.test.js` 使用 Node 原生 test runner，覆盖纯格式化逻辑。
- 静态检查：`ruff`（E/F/I/W）+ `bandit`（基线） + `pip-audit`。
- CI：前端测试/构建、后端 lint/测试、安全扫描、镜像构建与冒烟。
