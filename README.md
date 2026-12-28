# MoeGate

轻量级 Docker 容器管理网关，专为 CTF 动态靶机、在线实验室与临时演示环境设计。支持 Dockerfile、Docker Compose 与镜像快速部署，提供自动销毁、FRP 穿透、资源限制与 WebUI 管理能力。

![Python](https://img.shields.io/badge/Python-3.11-blue) ![Flask](https://img.shields.io/badge/Flask-3.1-black) ![Docker](https://img.shields.io/badge/Docker-Engine-2496ED)

![示例截图](https://github.com/user-attachments/assets/25bb04a5-12bf-4d04-b036-01d60a71144f)

## 特性

专为 CTF 动态靶场设计，Compose 模板变量开箱即用，支持单容器单 FLAG、多容器多 FLAG、多容器单 FLAG 三种注入模式。

### 容器编排

- 多模式创建：Dockerfile 构建 / Compose 编排 / 镜像拉取，环境变量从 API 与 WebUI 传入后合并到所有服务实例
- 动态变量注入：创建时自动解析 Compose 的 `${VAR}`，按槽位分配 FLAG
- 生命周期：自动到期销毁、续期、重启、异步删除；到期巡检顺带检查健康状态与异常退出码并推 Webhook
- 批量创建：按台数顺序执行，逐台显示进度与失败原因，连续失败自动停止

### 资源与网络

- 内存、CPU 核数、CPU Shares 限制；线程安全的端口自动分配（范围可配）
- 受管网络：子网与网关校验，Compose 项目自动分配子网
- FRP 穿透：容器创建后自动注册 frpc 代理，支持 TCP/HTTP，详见 [docs/frp.md](docs/frp.md)

### 运维能力

- SSE 流式日志：构建与拉取镜像实时输出，镜像拉取设有总时长上限，仓库不可达不会挂死
- 告警 Webhook：通用 JSON 与飞书机器人卡片；可按类别勾选（靶机异常 / 系统资源 / 容器生命周期），默认推前两类，可用 `POST /api/v1/alerts/test` 验证
- 受管镜像与私有仓库：自动登记、悬空清理、引用约束；按 registry host 自动鉴权，密码脱敏返回
- 运行态配置：容器默认值、镜像源、网络池、限流、告警、访问控制、FRP 与配额均可在 WebUI 修改，默认落盘并跨重启恢复；`GET /settings/export` / `POST /settings/import` 可迁移备份（不含凭证）
- 流量取证：共享 netns 的 tcpdump sidecar，pcap 落盘 + 摘要 + 告警，WebUI 内置取证面板；靶机销毁后 pcap 仍可下载，详见 [docs/traffic-capture.md](docs/traffic-capture.md)
- 容器日志：stdout + stderr 快照与 SSE 跟随，WebUI 卡片「日志」按钮直接查看，详见 [docs/api-containers.md](docs/api-containers.md)

### 安全与隔离

- 双模式 API 认证：脚本用 `X-API-Key` Header，WebUI 用 HttpOnly Cookie Session（密钥不进入 JavaScript）
- 首次启动凭证：缺失或仍是占位值时自动生成，打印到终端并写入 `ALLOWED_BASE_DIR/.moegate/credentials.json`
- 一次性登录票、会话吊销、Cookie 模式 CSRF 防护、IP 限流、路径白名单、CORS、请求体校验、可选 WebUI Basic 认证
- 只管理自身创建的容器（`moegate.managed=true`），创建前静态检查 Dockerfile 常见坑，只告警不阻断
- 调用者身份：共享密钥签名的 `X-MoeGate-*` 头声明归属，列表/续期/删除/取证按归属隔离，详见 [docs/identity.md](docs/identity.md)

### WebUI

- Vue 3 + Tailwind CSS，容器 / 创建 / 镜像 / 网络 / FRP / 系统 / 配置七个页面
- 登录后用 Cookie 调 API，密钥不进浏览器存储；顶栏展示服务健康、API Base 与刷新间隔，页面级错误边界防白屏
- 标签页按需加载，静态资源构建期预压缩 brotli/gzip 并按内容 hash 长期缓存
- 容器详情按需采样 CPU / 内存 / 网络 / 磁盘，配置集中在「配置」页

## 快速开始

Docker 部署（推荐）：

```bash
cp .env.example .env   # 编辑 .env，API_KEY 可留空
docker compose up -d --build
```

Compose 构建默认使用国内多架构基础镜像源，`amd64` 与 `aarch64`/`arm64` 均可直接构建；镜像源覆盖与交叉构建见 [docs/deploy.md](docs/deploy.md)。

裸机部署（Python 3.11，与 Docker 镜像一致）：

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

两种方式下 `API_KEY` 留空都会在首次启动自动生成并打印到终端，同时写入 `ALLOWED_BASE_DIR/.moegate/credentials.json`。启动后访问 `http://localhost:8080`。更多配置与生产建议见 [docs/deploy.md](docs/deploy.md)。

## 项目结构

```
app.py                  # Flask 入口（应用工厂、错误处理、静态托管）
config/                 # 配置加载、校验与首次启动凭证
core/                   # 事件总线、异常、日志、响应、指标、关停钩子
infra/                  # Docker 客户端（单例、自动重连）
middleware/             # 认证、CSRF、限流、请求校验、Session、调用者身份
routes/                 # API 路由（按资源拆分）
services/
  container/            # 构建、Compose、生命周期、端口、日志、流量取证
  frp/                  # FRP 代理管理、配置解析
  image.py / network.py / registry.py
  runtime_settings.py   # 运行态设置读写与落盘恢复
utils/                  # 销毁任务、告警、凭证/镜像存储、路径校验等
frontend/               # Vue 3 WebUI 源码
static/                 # WebUI 构建产物
tests/                  # pytest 后端测试
docs/                   # 部署、API、架构与安全文档
deploy/compose/         # Compose 叠加示例（Socket Proxy、FRP）
deploy/tap/             # 流量取证 sidecar 镜像
examples/challenges/    # 动态靶机场景模板（Dockerfile / 显式 image / 共享 FLAG）
.github/workflows/      # CI 与发布流程
pyproject.toml          # ruff / pytest / coverage 配置
Makefile                # 常用开发命令
```

## API

完整接口见 [docs/api.md](docs/api.md)。`/api/v1/*` 两种认证方式二选一：`X-API-Key` Header（适合 curl 与自动化脚本），或 WebUI 登录后的 HttpOnly Session Cookie（生产推荐）。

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

Compose 文件的 `environment` 和 `command` 支持 `${VAR}` 占位符，创建时自动解析：

```yaml
services:
  web:
    image: nginx:latest
    environment:
      - FLAG=${FLAG}
    command: ["/bin/sh", "-c", "echo '${FLAG}' > /flag && nginx -g 'daemon off;'"]
```

三种 FLAG 模式：

- **单容器单 FLAG**：API 传入的 `env` 完整注入（单 FLAG 传 `env.FLAG`），compose 写不写 `${FLAG}` 都生效
- **多容器多 FLAG**：各 service 用自定义槽位（如 `${DEDECMS_FLAG}`）引用自己的 flag，按变量名对号入座，不跨服务泄漏
- **多容器单 FLAG（默认）**：`FLAG` 注入所有 service，适合 SSRF 入口 + 内网 flag 服务这类协同题

被引用但未赋值的变量会自动生成 `flag{uuid}`；需要多容器各自不同 flag 时用不同变量名（`${WEB_FLAG}` / `${DB_FLAG}`）分别下发。

> MoeGate 使用简化 Compose 子集，支持 `image`/`build`/`ports`/`command`/`environment`/`networks`、bind mount `volumes`、`privileged`（`COMPOSE_POLICY=ctf`）；不支持 named volume 与 `network_mode: host`。详见 [docs/compose.md](docs/compose.md)。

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

也可以直接用 `make install-dev` / `make test` / `make lint` / `make build-webui`。测试不依赖真实 `.env`，`tests/conftest.py` 会补齐最小运行环境。

## 文档

- 部署与配置：[docs/deploy.md](docs/deploy.md)、[deploy/compose/README.md](deploy/compose/README.md)
- API：[docs/api.md](docs/api.md) 索引，下分认证、容器、镜像、网络、FRP、系统、创建参数与响应约定八篇
- 运行机制：[docs/architecture.md](docs/architecture.md)、[docs/concurrency.md](docs/concurrency.md)、[docs/compose.md](docs/compose.md)、[docs/frp.md](docs/frp.md)、[docs/traffic-capture.md](docs/traffic-capture.md)、[docs/identity.md](docs/identity.md)
- 参考：[docs/features.md](docs/features.md)、[docs/SECURITY.md](docs/SECURITY.md)、[CONTRIBUTING.md](CONTRIBUTING.md)

## FAQ

**为什么看不到宿主机容器？容器列表为空？** MoeGate 默认只管理自身创建的资源（`moegate.managed=true`），避免误删或影响现有业务。

**支持 Docker Swarm / Kubernetes 吗？** 当前仅支持 Docker Engine 与 Docker Compose。

**网络无法更新/删除？** 被容器占用的网络禁止操作，需先释放容器。

**镜像删除失败？** 可能仍被容器引用，或同一镜像有多个 tag 需要 `force=true`。

**设置重启后丢失？** 默认不会。`RUNTIME_STORE_PERSIST=true` 时运行态修改写入 `ALLOWED_BASE_DIR/.moegate/runtime_settings.json`，进程重启后恢复；设为 `false` 才退化为仅当前进程生效。

**忘记 API Key 了？** 查看 `ALLOWED_BASE_DIR/.moegate/credentials.json`，或删除该文件后重启让程序重新生成（会打印到启动日志）。

**续期/到期时间存在哪里？** 创建时在容器 labels 写入初始值；Docker labels 创建后不可变，续期与到期变更同步写入 `ALLOWED_BASE_DIR/.moegate/lifecycle.json`，重启后据此重建调度。删除容器时清理对应记录。

**告警会自动推送吗？** 会。配置 `ALERT_WEBHOOK_URL` 后，按启用类别推送：默认靶机异常与系统资源（磁盘阈值）；容器创建/销毁需勾选「容器生命周期」。也可设 `ALERT_ENABLED_CATEGORIES`。走后台队列，不阻塞接口；飞书机器人 URL 会自动适配卡片格式。
