# 部署指南

## 环境要求

| 依赖 | 版本 | 说明 |
|------|------|------|
| Python | **3.11**（官方支持） | 裸机部署；Docker 镜像已固定 `python:3.11-slim` |
| Docker Engine | 20.10+ | 需可访问 Docker Daemon |
| 架构 | amd64 / arm64（aarch64） | Docker 基础镜像与依赖均提供多架构版本 |
| Node.js | 18+ | 仅本地构建 WebUI 时需要 |

### 版本口径

| 类别 | Python | Flask | 说明 |
|------|--------|-------|------|
| **官方支持** | 3.11 | 3.1 | Docker 镜像、CI、文档与 `requirements.txt` 锁定以此为基准 |

## 快速部署（裸机）

```bash
pip install -r requirements.txt
cp .env.example .env   # 编辑 .env
python app.py
```

启动后访问 `http://localhost:8080`。

## Docker 部署（推荐）

```bash
cp .env.example .env

# 编辑 .env：ALLOWED_BASE_DIR 为容器内绝对路径；API_KEY 可留空（首次启动自动生成并打印）

docker compose up -d --build
```

说明：

- 镜像多阶段构建：Node 构建 WebUI → Python slim + gunicorn
- 容器内以非 root 用户 `moegate` 运行；entrypoint 会将该用户加入 `docker.sock` 所在组
- 挂载 `/var/run/docker.sock` 以管理宿主机容器（等效 root，见 [SECURITY.md](SECURITY.md#docker-socketh1)）
- 数据目录 `moegate-data` 命名卷映射到 `ALLOWED_BASE_DIR`（构建白名单根目录）；默认由 Docker 管理卷，无需本机路径
- 若需 bind 到宿主机目录，可叠加 `docker-compose.override.yml` 或参考下方示例
- 健康检查：`GET /healthz`
- 默认 `SHUTDOWN_DESTROY_CONTAINERS=false`，重启 MoeGate 不会删除受管容器

### 架构支持与镜像源（amd64 / arm64）

MoeGate 自身不含架构相关代码。构建使用的基础镜像（`node:22-alpine`、`python:3.11-slim`、取证 sidecar 的 `alpine:3.20`）、前端原生依赖（rolldown / lightningcss）与 Python 依赖（psutil / PyYAML 等）均提供 `linux/amd64` 与 `linux/arm64`（aarch64）版本。在 arm64 主机上直接执行 `docker compose up -d --build` 即可，无需声明 `platform`。

默认使用的镜像源：

| 用途 | 位置 | 说明 |
|------|------|------|
| Compose 构建基础镜像 / FRP / Socket Proxy | `docker-compose.yml`、`deploy/compose/*.yml` 默认值 | `docker.1ms.run` 多架构镜像源，amd64 / arm64 共用同一 tag |
| 单独 `docker build` 的基础镜像 | `Dockerfile` 默认值 | 上游多架构镜像 `node:22-alpine`、`python:3.11-slim`，可用 `--build-arg` 覆盖 |
| npm | `Dockerfile` 的 `NPM_REGISTRY` | `registry.npmmirror.com` |
| PyPI | `Dockerfile` 的 `PIP_INDEX_URL` | `mirrors.aliyun.com/pypi/simple/` |
| Debian APT / Alpine APK | `Dockerfile`、`deploy/tap/Dockerfile` | `mirrors.aliyun.com` |

以上均可覆盖（写入 `.env` 即生效）：

- 构建：`NODE_IMAGE` / `PYTHON_IMAGE` / `NPM_REGISTRY` / `APT_MIRROR` / `PIP_INDEX_URL` / `PIP_TRUSTED_HOST`
- 可选组件：`DOCKER_SOCKET_PROXY_IMAGE` / `FRPC_IMAGE` / `FRPS_IMAGE`

例如把基础镜像 / FRP 换到另一个 Docker Hub 加速源（DaoCloud）：

```dotenv
NODE_IMAGE=docker.m.daocloud.io/library/node:22-alpine
PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.11-slim
FRPC_IMAGE=docker.m.daocloud.io/snowdreamtech/frpc:0.58.0
FRPS_IMAGE=docker.m.daocloud.io/snowdreamtech/frps:0.58.0
# 部分镜像源不代理 tecnativa/docker-socket-proxy（DaoCloud 会返回 403），保持默认 1ms.run
# DOCKER_SOCKET_PROXY_IMAGE=docker.1ms.run/tecnativa/docker-socket-proxy:latest
```

注意：华为云 `swr.cn-north-4.myhuaweicloud.com/ddn-k8s/...` 镜像源通常按 CPU 架构分 tag，arm64 需使用 `-linuxarm64` 后缀（如 `node:22-alpine-linuxarm64`）；Compose 默认已改用多架构的 `docker.1ms.run` 源，避免在 arm64 主机上误拉 amd64 镜像。不同加速源的覆盖范围会变化，切换前请先确认目标镜像与架构可用。

`.github/workflows/release.yml` 发布到 GHCR 的镜像由 Buildx 同时构建 `linux/amd64` 与 `linux/arm64`；`docker pull` / `docker compose` 会自动选择当前主机架构。CI 也会用 QEMU 构建并冒烟测试 arm64 镜像。

`Dockerfile` 不声明 `# syntax=docker/dockerfile:1`，以免 BuildKit 额外从 Docker Hub 拉取前端镜像；如果后续手动加回该指令，国内环境可能卡在 `resolve image config for docker-image://docker.io/docker/dockerfile:1`。

MoeGate 创建的题目镜像（Dockerfile 中的 `FROM`、手动 `docker pull`）若未写镜像源前缀，仍会从 Docker Hub 拉取，建议给宿主机 Docker Daemon 配置国内加速源，示例见 [deploy/docker/daemon.json.example](../deploy/docker/daemon.json.example)（已有配置请合并 `registry-mirrors`，不要直接覆盖）：

```bash
sudo mkdir -p /etc/docker
sudo cp deploy/docker/daemon.json.example /etc/docker/daemon.json
sudo systemctl restart docker
```

`registry-mirrors` 仅对 `docker.io` 生效；使用其他仓库地址的镜像需自行替换前缀。`examples/challenges/` 中的题库 Dockerfile 已默认使用国内多架构 Python 基础镜像，并可用 `--build-arg PYTHON_IMAGE=...` 覆盖。

验证当前构建架构：

```bash
docker version --format '{{.Server.Arch}}'                        # arm64
docker compose up -d --build
docker image inspect moegate:latest --format '{{.Architecture}}'  # arm64
```

如需在 amd64 机器上交叉构建 arm64（需 buildx 与 QEMU/binfmt）：

```bash
docker buildx build --platform linux/arm64 -t moegate:arm64 --load .
# 同时发布两种架构（需要推送到镜像仓库）：
docker buildx build --platform linux/amd64,linux/arm64 -t <registry>/moegate:latest --push .
```

取证 sidecar 默认使用国内多架构 Alpine 镜像并改用阿里云 apk 源，也可提前构建（覆盖镜像源时加 `--build-arg ALPINE_IMAGE=...`）：

```bash
docker build -t moegate-tap:latest deploy/tap
```

### 数据目录 bind 挂载（可选）

默认 `docker-compose.yml` 使用 Docker 命名卷。若希望数据落在宿主机固定路径：

```yaml

# docker-compose.override.yml
services:
  moegate:
    volumes:
      - /path/on/host/containers:${ALLOWED_BASE_DIR:-/data/containers}
```

请将 `/path/on/host/containers` 替换为实际路径，并确保目录存在且容器进程可写。

### 容器生命周期持久化

受管容器的续期次数与到期时间：

- **创建时**：写入 Docker labels（`moegate.expires_at`、`moegate.renew_count`）
- **续期后**：labels 不可变，变更写入进程内缓存，并持久化到 `ALLOWED_BASE_DIR/.moegate/lifecycle.json`
- **进程重启**：reconcile 从 JSON 重建到期调度；容器删除时清理对应记录

裸机部署时该文件位于 `ALLOWED_BASE_DIR` 下；Docker 部署时在 `moegate-data` 卷内（通常为 `/data/containers/.moegate/lifecycle.json`）。

### 运行态设置持久化

默认 `RUNTIME_STORE_PERSIST=true`：面板 / 运行态 API 的修改会写入 `ALLOWED_BASE_DIR/.moegate/runtime_settings.json`：

- **进程重启**时 `create_app()` 从该文件恢复（优先级高于启动时 `.env` 中的同名字段）
- 设为 `false` 则仅当前进程内存生效，重启回滚为 `.env`

只有**设置项**走这个文件；限流计数、一次性登录票、端口预留、会话吊销 epoch、销毁任务状态都是进程内状态，多 worker 之间不会同步。启动时若检测到多 worker 会打 warning。

### 生产 gunicorn 命令（裸机）

MoeGate 使用内存状态与进程内调度，**只能单 worker**。线程数决定能同时处理多少请求，而每条 SSE（日志跟随/镜像拉取）在 `gthread` 下会独占一个线程，所以默认给到 32 个线程：

```bash
gunicorn -w 1 -k gthread --threads 32 -b 0.0.0.0:8080 --timeout 120 app:app
```

Docker 镜像 `CMD` 已是上述命令；Compose 默认单副本。扩副本须共享 `ALLOWED_BASE_DIR` 并开 `ENABLE_SHARED_QUOTA`（进程内状态仍不跨实例）。本地请在 Docker/WSL 跑 API。

SSE 并发另有硬上限 `SSE_MAX_CONCURRENT_STREAMS`（默认 8），超出直接返回 429 + `Retry-After`，避免少量跟随把线程池占满、连登录都排不上。按实际人数调整线程数与这个上限，保持「线程数 > 流上限 + 10」左右。

## 配置说明

完整配置见根目录 `.env.example`，以下为必填项和常用项：

| 变量 | 必填 | 说明 |
|------|------|------|
| `API_KEY` | 建议 | API 密钥。未设置或仍为占位值时，首次启动随机生成并打印到终端，持久化到 `ALLOWED_BASE_DIR/.moegate/credentials.json`（生产须 ≥32 字符） |
| `API_SESSION_SECRET` | 建议（Cookie 登录） | Session 签名密钥；未设置时与 `API_KEY` 一并自动生成，且保证不同 |
| `ALLOWED_BASE_DIR` | **是** | Dockerfile/Compose 构建路径白名单根目录；Docker 部署时为容器内绝对路径 |
| `API_PORT` | | 监听端口（默认 `8080`；Docker 映射 `${API_PORT:-8080}:8080`） |
| `ENABLE_WEBUI` | | 是否托管 WebUI（默认 `True`） |
| `WEBUI_BASIC_AUTH_USER` / `WEBUI_BASIC_AUTH_PASSWORD` | | 两者均配置时，WebUI 启用 Basic 认证 |
| `SHUTDOWN_DESTROY_CONTAINERS` | | 进程退出时是否销毁受管容器（默认 `false`） |
| `SSE_MAX_CONCURRENT_STREAMS` | | 同时允许的流式连接数（默认 `8`），超出返回 429 |
| `ALERT_ENABLED_CATEGORIES` | | 启用的告警类别（`container_health,system_resource[,container_lifecycle]`；未设置默认前两类，留空关闭） |
| `ALERT_DISK_PERCENT` | | 磁盘占用告警阈值（默认 `85`，`0` 关闭巡检） |
| `EXPIRE_RECONCILE_INTERVAL_SEC` | | 容器到期扫描间隔（默认 `60`） |
| `MAX_RENEW_TIMES` | | 单容器最大续期次数（默认 `3`） |
| `ENABLE_SHARED_QUOTA` | | 多实例共享数据目录时协调容器名额（默认 `true`） |
| `RUNTIME_STORE_PERSIST` | | 运行态设置落盘并跨重启恢复（默认 `true`） |
| `API_ALLOWED_IPS` | | API Key 调用方 IP/CIDR 白名单（逗号分隔；空=不限制；不影响 WebUI） |
| `LOCK_RUNTIME_QUOTA_TO_BOOT` | | 禁止运行态 API 抬高 `MAX_CONTAINERS` / `MAX_RENEW_TIMES`（默认 `true`） |
| `ENABLE_PUBLIC_METRICS` | | 注册 `/metrics` 端点（须配合 `METRICS_TOKEN`；生产模式启用时 token 必填） |
| `METRICS_TOKEN` | 启用 `/metrics` 时 **是** | 抓取 `/metrics` 时须在请求头携带 `X-Metrics-Token`（不支持 query token；未配置 token 时返回 401） |
| `IMAGE_SOURCE` | | 全局镜像前缀，拉取镜像时自动拼接（如 `docker.1ms.run`） |
| `ALLOW_BUILD_IMAGE_REUSE` | | 同名 tag 是否跳过重建（默认 `true`）；关复用后每次强制 build，`delete_image` 更安全 |
| `IMAGE_PULL_TIMEOUT_SEC` | | 镜像自动拉取的总时长上限（默认 `300`）；仓库不可达时不再无限挂起 |
| `MOEGATE_NODE_SECRET` | | 调用者身份签名密钥；留空则不按归属隔离（见 [identity.md](identity.md)） |
| `MOEGATE_REQUIRE_IDENTITY` | | 拒绝未签名的 API Key 直调（默认 `true`；WebUI 会话始终按管理员放行） |
| `MOEGATE_ENFORCE_OWNERSHIP` | | 按归属过滤容器（默认 `true`；置 `false` 只记录身份、不隔离） |
| `MAX_CONTAINERS` | | 最大同时运行容器数（默认 `30`） |
| `MAX_TIME` | | 容器最大运行时长，秒（默认 `3600`） |
| `MIN_PORT` / `MAX_PORT` | | 端口映射范围（默认 `20000`-`30000`；须满足 `MAX_PORT - MIN_PORT >= MAX_CONTAINERS`） |
| `CONTAINER_MEMORY_LIMIT` | | 内存限制（默认 `512m`） |
| `CONTAINER_CPU_LIMIT` | | CPU 核数限制 |
| `CONTAINER_CPU_SHARES` | | CPU Shares（默认未设时创建逻辑回退 `1024`） |
| `ENABLE_FRP` | | 启用 FRP 穿透（需配置其余 `FRP_*` 变量） |
| `FRP_SERVER_ADDR` | FRP 启用时 | frps 地址（Compose 联调可为服务名 `frps`） |
| `FRP_SERVER_PORT` | | frps 端口（默认 `7000`） |
| `FRP_ADMIN_IP` | | frpc 管理 API 地址（裸机 `127.0.0.1`；Docker 内 frpc 为 Compose 服务名 `frpc`） |
| `FRP_ADMIN_PORT` | | frpc 管理 API 端口（默认 `7400`） |
| `FRP_ADMIN_USER` / `FRP_ADMIN_PASSWORD` | | frpc `[webServer]` 凭据 |
| `FRP_LOCAL_IP` | | 自动注册代理 localIP（默认 `127.0.0.1`；Docker 内 frpc 用 `host.docker.internal`；仅启动配置） |
| `FRP_USE_DOMAIN` / `FRP_DOMAIN_SUFFIX` / `FRP_VHOST_HTTP_PORT` | | HTTP 虚拟主机模式（可选） |
| `COMPOSE_MANAGED_SUBNET_POOL` | | Compose 子网地址池（默认 `172.30.0.0/16`） |
| `COMPOSE_MANAGED_SUBNET_PREFIX` | | Compose 子网前缀长度（默认 `24`） |
| `COMPOSE_POLICY` | | Compose 启动策略：`ctf`（默认）或 `strict` |
| `COMPOSE_UNSUPPORTED` | | 永久不支持字段：`warn`（默认）或 `error` |
| `COMPOSE_DEPENDENCY_WAIT_SEC` | | 按 `depends_on` 启动后等待服务进入 running 的秒数（默认 20；0 关闭；不做 healthcheck） |
| `ALERT_WEBHOOK_URL` / `ALERT_WEBHOOK_TIMEOUT` | | 告警 Webhook；类别由 `ALERT_ENABLED_CATEGORIES` 或设置页勾选；也可用 `POST /api/v1/alerts/test` 手动验证 |
| `TRUST_PROXY_HEADERS` / `TRUSTED_PROXY_IPS` | | 反向代理真实 IP（生产启用前者时后者必填） |
| `CORS_ALLOWED_ORIGINS` | | 浏览器跨域白名单（逗号分隔） |
| `RATE_LIMIT_PER_MIN` / `AUTH_FAILURE_LIMIT_PER_MIN` | | IP 限流与认证失败封禁（默认 `60` / `10`） |
| `TRAFFIC_CAPTURE_QUOTA_MB` | | 单个靶机/service 的 pcap 总量上限（默认 `1024`，`0` 不限制） |
| `AUDIT_LOG_FILE` | | 审计日志独立落盘（可选）；所在目录必须对容器内 `moegate` 用户可写 |

完整列表与 Session/CSRF/SSE/日志等变量见根目录 `.env.example`。

## 探活与监控

| 端点 | 认证 | 说明 |
|------|------|------|
| `GET /healthz` | 无 | Liveness：仅返回 HTTP 200/503，不暴露组件细节 |
| `GET /metrics` | `X-Metrics-Token` | Prometheus 文本指标；端点可见条件为 `ENABLE_PUBLIC_METRICS=true` 或已配置 `METRICS_TOKEN`，访问时 token 必填 |

## Docker Socket Proxy（H1 缓解）

默认 `docker-compose.yml` 直接挂载宿主机 socket。**推荐生产**叠加 Socket Proxy：

```bash
docker compose -f docker-compose.yml -f deploy/compose/socket-proxy.example.yml up -d --build
```

该方案通过 [Tecnativa/docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy) 禁止 `exec`、`swarm` 等端点，并将 MoeGate 的 `DOCKER_HOST` 指向代理；叠加文件使用 `volumes: !override` 覆盖挂载列表以移除 `docker.sock`（Compose v5 上勿用 `!reset`，会丢 volumes）。可按需调整代理环境变量；**不能**替代网络隔离与强密钥。

更多叠加示例见 [deploy/compose/README.md](../deploy/compose/README.md)。

## 生产环境建议

完整威胁模型与 Docker Socket 风险说明见 [SECURITY.md](SECURITY.md)。

- 将 `API_DEBUG` 设为 `False`
- 替换 `API_KEY` 为强随机密钥，并定期轮换
- 配置独立的 `API_SESSION_SECRET`（启用 Cookie 登录时必填）
- WebUI 仅使用 Cookie Session 认证，API Key 不进入浏览器 `localStorage`
- 限制 API 仅内网/VPN/反代后可访问；评估 `deploy/compose/socket-proxy.example.yml`
- 保持 `ENABLE_API_CSRF=true`（Cookie 登录时的变更 API CSRF 防护）
- 谨慎配置 `ALLOWED_BASE_DIR`，防止目录越权
- 配置 `WEBUI_BASIC_AUTH_*` 或仅内网暴露 WebUI
- 若部署在反向代理后：启用 `TRUST_PROXY_HEADERS=true` 并配置 `TRUSTED_PROXY_IPS`（反代来源 IP/CIDR）
- 配置 `CORS_ALLOWED_ORIGINS` 限制跨域来源；调试模式默认允许 `localhost:5173`
- 使用 TLS 终止于 Nginx/Caddy/Traefik，不要直接暴露 HTTP 到公网

### 反向代理示例（Nginx）

```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
}
```

## 多实例限制

MoeGate 的容器缓存、限流、销毁任务状态均为**单进程内存**实现。水平扩展多实例会导致：

- 限流失效
- 销毁任务状态不可共享

**容器名额**：默认启用 `ENABLE_SHARED_QUOTA=true`，在共享 `ALLOWED_BASE_DIR` 卷时通过 `.moegate/quota_reservations.json` 与文件锁协调预留，可缓解多副本超额创建；到期调度与缓存仍不跨进程共享。

生产环境请使用 **单实例 + 单 worker**，或接受上述限制并在文档中明确。

## 前端开发

默认后端托管 `static/` 下的构建产物。构建时会写入 `static/.moegate-build.json`（版本与构建时间）；启动时若缺失该文件会记录 warning。

构建阶段同时生成 `.br` / `.gz` 预压缩文件：后端按 `Accept-Encoding` 直接下发压缩产物（不在请求线程里压缩），并给 `assets/` 下带 hash 的文件加 `Cache-Control: immutable`，入口 `index.html` 保持 `no-cache`。反向代理若再压一次会白费 CPU，建议对 `text/javascript`、`text/css` 关闭 gzip（`gzip off`）或直接透传。

如需热更新开发：

```bash

# 1. 后端：.env 中设置 ENABLE_WEBUI=False，然后
python app.py

# 2. 前端
cd frontend && npm install && npm run dev
```

Vite 已配置代理，开发模式下 `/api` 请求会自动转发到后端。

构建产物：

```bash
cd frontend && npm run build

# 输出到 static/，并生成 .moegate-build.json；Flask 自动托管
```

Docker 构建会自动执行前端 build，无需手动提交 `static/` 更新。

### 裸机部署 WebUI

若未使用 Docker 镜像，更新 WebUI 后须重新构建：

```bash
cd frontend && npm ci && npm run build
```

创建容器时可通过请求头 `X-User-Id` 或 `X-Operator-Id` 传递操作者标识，写入容器 label `moegate.created_by` 便于追溯。

## 测试与静态检查

```bash
pip install -r requirements-dev.txt

pytest -q                                  # 后端全量
pytest -q --cov --cov-report=term-missing  # 覆盖率
ruff check app.py config core infra middleware routes services utils tests

cd frontend && npm test                    # 前端纯函数测试
cd frontend && npm run build               # 同时校验模板可编译
```

测试自带最小运行环境（`tests/conftest.py`），不需要准备 `.env`，也不会写入真实的 `ALLOWED_BASE_DIR`。

CI（`.github/workflows/ci.yml`）会依次执行：前端测试 + 构建、后端 ruff + pytest、pip-audit + bandit、Docker 构建（amd64 + arm64，arm64 经 QEMU）与接口冒烟。提交前本地跑一遍上述命令即可覆盖大部分失败原因。

## Compose 启动策略

| 能力 | `ctf`（默认） | `strict` |
|------|---------------|----------|
| `privileged` | 允许 | 拒绝 |
| 高危 `cap_add`（如 `SYS_ADMIN`） | 允许 | 拒绝 |
| `network_mode` / `ipc` / `pid: host` | **不支持**（SDK 不实现；默认 warn，见 `COMPOSE_UNSUPPORTED`） | 策略层额外拒绝 |
| Docker Socket、`/etc` 等敏感 bind mount | **始终拒绝**（与策略无关） | 始终拒绝 |

环境变量：`COMPOSE_POLICY=strict`（见 `.env.example`）。完整字段说明见 [compose.md](compose.md) 与 [SECURITY.md](SECURITY.md)。

## FRP 穿透

详见 [frp.md](frp.md)。Compose 叠加示例见 [deploy/compose/README.md](../deploy/compose/README.md)。

| 文件 | 说明 |
|------|------|
| [deploy/compose/frp.example.yml](../deploy/compose/frp.example.yml) | 独立 compose，同机运行 moegate + frpc（`frpc.toml` 在仓库根目录） |
| [deploy/compose/frpc.example.yml](../deploy/compose/frpc.example.yml) | 与根 `docker-compose.yml` 叠加，仅追加 frpc |
| [deploy/compose/frps.example.yml](../deploy/compose/frps.example.yml) | 与 `frp.example.yml` 叠加，同网启动 frps（需 `deploy/compose/frps.toml`） |
| [deploy/compose/frps.example.toml](../deploy/compose/frps.example.toml) | frps 配置模板，复制为 `frps.toml` |
| [docker-compose.frp-test.yml](../docker-compose.frp-test.yml) | 根目录联调叠加：frps + frpc + `FRP_LOCAL_IP=host.docker.internal` |
