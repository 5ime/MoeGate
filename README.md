# MoeGate

轻量级 Docker 容器管理网关，专为 CTF 动态靶机、在线实验室与临时演示环境设计。支持 Dockerfile、Docker Compose 与镜像快速部署，提供自动销毁、FRP 穿透、资源限制与 WebUI 管理能力。

![Python](https://img.shields.io/badge/Python-3.11-blue) ![Flask](https://img.shields.io/badge/Flask-3.1-black) ![Docker](https://img.shields.io/badge/Docker-Engine-2496ED)

![示例截图](https://github.com/user-attachments/assets/b8f64b98-7ca0-4417-aef6-3bf50b1b7f66)

## 特性

**专为 CTF 动态靶场设计** — Compose 模板变量解析，支持单容器单 FLAG、多容器多 FLAG、多容器单 FLAG（默认）三种注入模式，开箱即用。

### 容器编排

- 多模式创建：Dockerfile 构建 / Docker Compose 编排 / 镜像名称拉取
- 动态变量注入：支持 Compose 模板变量解析，创建时自动完成参数替换
- 多 FLAG 支持：多容器多 FLAG 按自定义槽位独立注入，多容器单 FLAG 默认共享给所有 service
- 环境变量继承：支持 API 与 WebUI 动态传参，自动合并至所有服务实例
- 生命周期管理：自动到期销毁、续期、重启，异步删除
- 靶机健康告警：到期巡检顺带检查 healthcheck 与异常退出码，命中即推 Webhook
- 批量创建：按台数顺序创建，逐台显示进度与失败原因，连续失败自动停止

### 资源与网络

- 资源限制：内存、CPU 核数、CPU Shares
- 端口管理：线程安全的自动分配，范围可配
- 受管网络：子网/网关校验，Compose 项目自动分配子网
- FRP 穿透：容器创建后自动注册 frpc 代理，支持 TCP/HTTP

### 运维能力

- SSE 流式日志：构建与拉取镜像过程实时输出；镜像拉取有总时长上限，仓库不可达时不会无限挂起
- 告警 Webhook：支持通用 JSON 与飞书机器人卡片；默认推送靶机异常与磁盘超阈值（带冷却去重），创建/销毁需 `ALERT_LIFECYCLE_NOTIFICATIONS=true`；也可用 `POST /api/v1/alerts/test` 手动验证
- 受管镜像：自动登记、悬空清理、引用关系约束
- 私有仓库：登记 registry 地址与凭证（密码脱敏返回），拉取时按 host 自动鉴权
- 运行态配置：容器默认值、镜像源、网络池、取证参数、Compose 策略、限流、告警、访问控制、FRP 与配额均可在 WebUI 修改，默认落盘并跨重启恢复
- 配置导出/导入：`GET /settings/export` / `POST /settings/import`，逐段校验、不含任何凭证，便于迁移与备份
- **流量取证**：每个靶机可附带共享 netns 的 tcpdump sidecar，pcap 落盘 + 摘要 + 自动化信号告警；支持按请求参数 `traffic_capture` 逐台开关，WebUI 内置取证面板（时间线 + pcap 下载）。停止抓包持久生效，靶机销毁后留存 pcap 仍可下载/摘要，证据读取写入审计日志
- **容器日志**：`GET /api/v1/containers/<id>/logs` 读取受管容器的 stdout + stderr（自动解 docker 多路复用帧头，支持 `tail` / `timestamps` / `since`）；`GET /api/v1/containers/<id>/logs/stream` 以 SSE 流式跟随（`max_seconds` 默认 300、`max_lines` 默认 5000，空闲容器也按时结束）。WebUI 容器卡片「日志」按钮查看，面板内可一键「跟随」实时输出

### 安全与隔离

- 双模式 API 认证：脚本/API 使用 `X-API-Key` Header；WebUI 使用 Cookie Session（密钥不进入 JavaScript）
- 首次启动凭证：`API_KEY` / `API_SESSION_SECRET` 缺失或仍是占位值时自动生成，打印到终端并写入 `ALLOWED_BASE_DIR/.moegate/credentials.json`
- 一次性登录票：`POST /api/v1/auth/login-ticket` 签发短时 ticket，凭链接免手输密钥登录
- 会话吊销：`logout` 只清当前会话，`logout-all` 可让全部已签发 Cookie 立即失效
- Cookie 模式下变更类请求启用 CSRF 防护（Double-Submit Cookie）
- IP 限流、路径白名单、CORS、请求体校验；可选 WebUI Basic 认证
- 容器隔离：只管理 MoeGate 创建的容器（`moegate.managed=true`），不影响宿主机
- 配置预检：创建前静态检查 Dockerfile 的常见坑（sed 转义分隔符、入口脚本缺执行位），只告警不阻断
- **调用者身份**：用共享密钥签名的 `X-MoeGate-*` 头声明调用者，靶机打上 `moegate.owner` 标签；列表、续期、删除、取证与 pcap 下载均按归属隔离，见 [docs/identity.md](docs/identity.md)

### WebUI

- Vue 3 + Tailwind CSS，容器 / 创建 / 镜像 / 网络 / FRP / 系统 / 配置七个页面
- 登录后通过 HttpOnly Cookie 调用 API，无需在浏览器存储密钥
- 顶栏展示服务健康、API Base 与自动刷新间隔；页面级错误边界避免单点渲染异常导致白屏
- 标签页按需加载（首屏只下发容器页），静态资源构建期预压缩 brotli/gzip 并按内容 hash 长期缓存
- 容器详情内可按需采样 CPU / 内存 / 网络 / 磁盘占用（`GET /api/v1/containers/<id>/stats`）
- 配置中心集中管理容器默认值（运行时长、端口池、资源限制）、运行配额、镜像源与私有仓库、网络池、告警、访问控制与会话安全
- 跨页设置统一收敛到「配置」页，容器/镜像/网络/概况页只保留本页操作，不再各挂一份「偏好设置」入口

## 快速开始

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # 编辑 .env
python app.py
```

启动后访问 `http://localhost:8080`。`API_KEY` 留空时首次启动会自动生成并打印到终端，同时写入 `ALLOWED_BASE_DIR/.moegate/credentials.json`。环境要求：**Python 3.11**（与 Docker 镜像一致），建议使用虚拟环境隔离依赖，详见 [docs/deploy.md](docs/deploy.md)。

## 项目结构

```
app.py                  # Flask 入口（应用工厂、错误处理、静态托管）
config/                 # 配置加载、校验与首次启动凭证
core/                   # 事件总线、异常、日志、响应、指标、关闭钩子
infra/                  # Docker 客户端（单例、自动重连）
middleware/             # 认证、CSRF、限流、请求校验、日志、Session
routes/                 # API 路由（按资源拆分）
services/
  container/            # 构建、生命周期、端口管理、Compose、日志、取证
  frp/                  # FRP 代理管理、配置解析
  image.py              # 受管镜像服务
  network.py            # 受管网络服务
  registry.py           # 私有仓库服务
  runtime_settings.py   # 运行态设置读写
utils/                  # 销毁任务、端口、路径校验、告警、镜像/凭证存储
frontend/               # Vue 3 WebUI 源码
  src/api/              # fetch 封装与错误归一化
  src/stores/           # Pinia 状态
  src/composables/      # 页面逻辑复用
  src/components/       # 页面与弹窗组件
  src/utils/            # 无框架依赖的纯函数（Node 原生测试）
static/                 # WebUI 构建产物
tests/                  # pytest 后端测试
deploy/compose/         # Docker Compose 叠加示例（FRP、Socket Proxy）
deploy/tap/             # 流量取证 sidecar 镜像（alpine + tcpdump）
pyproject.toml          # ruff / pytest / coverage 工具链配置
Makefile                # 常用开发命令
```

## API

完整 API 文档见 [docs/api.md](docs/api.md)（按资源拆分为认证、容器、镜像、网络、FRP、系统与创建参数七页）。

`/api/v1/*` 接口支持两种认证方式（二选一）：

- **Header**：请求头 `X-API-Key`（适合 curl、自动化脚本）
- **Cookie**：WebUI 登录后写入 HttpOnly Session Cookie（生产推荐）

主要接口：

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/auth/login` | API Key 换取 HttpOnly Session |
| `GET` | `/api/v1/containers` | 容器列表 |
| `POST` | `/api/v1/containers` | 创建容器 |
| `DELETE` | `/api/v1/containers/<id>` | 删除容器（异步） |
| `GET` | `/api/v1/containers/<id>/logs` | 容器日志快照 |
| `POST` | `/api/v1/images/pull` | 拉取镜像 |
| `GET/POST` | `/api/v1/registries` | 私有仓库列表 / 新增 |
| `GET/PUT` | `/api/v1/settings/*` | 运行态设置 |
| `GET` | `/api/v1/status` | 服务状态（含 uptime 与 WebUI 构建信息） |

```bash
# 从 Compose 创建，并注入全局环境变量
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path": "/var/containers/ctf-lab", "max_time": 3600, "env": {"DEDE_FLAG": "flag{custom}"}}'
```

## Compose 变量替换

Compose 文件的 `environment` 和 `command` 支持 `${VAR}` 占位符，MoeGate 会在启动前完成解析：

```yaml
services:
  web:
    image: nginx:latest
    environment:
      - FLAG=${FLAG}
    command: ["/bin/sh", "-c", "echo '${FLAG}' > /flag && nginx -g 'daemon off;'"]
```

支持三种 FLAG 模式：

- **单容器单 FLAG**：API 传入的 `env` 完整注入（单 FLAG 应传 `env.FLAG`），compose 写不写 `${FLAG}` 都生效
- **多容器多 FLAG**：各 service 用自定义槽位（如 `${DEDECMS_FLAG}`）引用自己的 flag，按变量名对号入座，不跨服务泄漏
- **多容器单 FLAG（默认）**：下发的 `FLAG` 注入**所有** service，多容器共用同一个值，适合 SSRF 入口 + 内网 flag 服务这类协同题

被引用但未赋值的变量（常见如 `FLAG`）会自动生成 `flag{uuid}` 格式的唯一值；
需要「多容器各自不同 flag」时，用不同的自定义变量名（`${WEB_FLAG}` / `${DB_FLAG}`）各自下发。

自定义变量名（即独立 FLAG 槽位）同样生效，例如 `env: {"DEDE_FLAG": "flag{xxx}"}` 可配合 compose 中的 `${DEDE_FLAG}` 使用。

> **注意**：MoeGate 使用简化 Compose 子集，支持 `image`/`build`/`ports`/`command`/`environment`/`networks`、**bind mount `volumes`**、`privileged`（`COMPOSE_POLICY=ctf` 时）等；**named volume**、`network_mode: host` 等不支持。详见 [docs/compose.md](docs/compose.md)。

## 开发与测试

后端（Python 3.11）：

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -q                    # 全部用例
pytest -q --cov              # 覆盖率报告
ruff check app.py config core infra middleware routes services utils tests
```

前端（Node.js 22）：

```bash
cd frontend
npm ci
npm test                     # Node 原生测试（纯函数）
npm run build                # 产物写入 ../static
npm run dev                  # 本地开发，API 代理到 127.0.0.1:8080
```

也可以直接使用 `make install-dev` / `make test` / `make lint` / `make build-webui`。测试不依赖真实 `.env`，`tests/conftest.py` 会补齐最小运行环境。

## 文档

| 文档 | 说明 |
|------|------|
| [docs/features.md](docs/features.md) | 功能清单：模块、API、WebUI 与测试覆盖 |
| [docs/architecture.md](docs/architecture.md) | 分层结构、请求链路、并发与错误处理约定 |
| [docs/api.md](docs/api.md) | API 索引：按资源分页 |
| [docs/api-auth.md](docs/api-auth.md) | 认证、登录票、会话吊销与 CSRF |
| [docs/api-containers.md](docs/api-containers.md) | 容器、Compose 项目、日志与流量取证 |
| [docs/api-create.md](docs/api-create.md) | 创建参数、FLAG 模式与响应说明 |
| [docs/api-images.md](docs/api-images.md) | 镜像列表、拉取、删除与清理 |
| [docs/api-networks.md](docs/api-networks.md) | 受管网络增删改查 |
| [docs/api-frp.md](docs/api-frp.md) | FRP 代理与配置接口 |
| [docs/api-system.md](docs/api-system.md) | 状态、运行时设置、导入导出、私有仓库、告警 |
| [docs/api-conventions.md](docs/api-conventions.md) | 统一响应格式、请求头、探活与状态码 |
| [docs/deploy.md](docs/deploy.md) | 部署、配置与前端开发 |
| [docs/SECURITY.md](docs/SECURITY.md) | 安全说明与威胁模型 |
| [docs/frp.md](docs/frp.md) | FRP 穿透配置 |
| [docs/compose.md](docs/compose.md) | Compose 变量替换机制 |
| [docs/traffic-capture.md](docs/traffic-capture.md) | 流量取证：pcap 抓取、摘要接口与取证工作流 |
| [docs/identity.md](docs/identity.md) | 调用者身份：签名头协议、归属隔离与开关 |
| [docs/concurrency.md](docs/concurrency.md) | 并发模型、锁的职责边界与几条关键契约 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 开发流程、代码规范与提交约定 |
| [deploy/compose/README.md](deploy/compose/README.md) | Docker Compose 叠加示例（Socket Proxy、FRP） |

## FAQ

**为什么看不到宿主机容器？** MoeGate 默认只管理自身创建的资源（`moegate.managed=true`），避免误删或影响现有业务。

**支持 Docker Swarm / Kubernetes 吗？** 当前仅支持 Docker Engine 与 Docker Compose。

**容器列表为空？** 同上，MoeGate 只展示自己创建的容器。

**网络无法更新/删除？** 被容器占用的网络禁止操作，需先释放容器。

**镜像删除失败？** 可能仍被容器引用，或同一镜像有多个 tag 需要 `force=true`。

**设置重启后丢失？** 默认不会。`RUNTIME_STORE_PERSIST=true` 时，运行态修改会写入 `ALLOWED_BASE_DIR/.moegate/runtime_settings.json`，进程重启后恢复；设为 `false` 才退化为仅当前进程生效（接口返回文案会明确标注）。

**忘记 API Key 了？** 查看 `ALLOWED_BASE_DIR/.moegate/credentials.json`，或删除该文件后重启让程序重新生成（会打印到启动日志）。

**续期/到期时间存在哪里？** 创建时在容器 labels 写入初始值；因 Docker labels 创建后不可变，续期与到期变更会同步写入 `ALLOWED_BASE_DIR/.moegate/lifecycle.json`，进程重启后据此重建到期调度。删除容器时会清理对应记录。

**告警会自动推送吗？** 会。配置 `ALERT_WEBHOOK_URL` 后，默认推送靶机异常（`container.unhealthy`）与磁盘超阈值（`ALERT_DISK_PERCENT`，默认 85%）；创建/销毁默认不推，需另开 `ALERT_LIFECYCLE_NOTIFICATIONS=true`。`ALERT_EVENT_NOTIFICATIONS=false` 可关掉自动告警、只保留手动测试。走后台队列、不阻塞接口；飞书机器人 URL 会自动适配卡片格式。
