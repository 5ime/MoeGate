# 架构说明

这份文档描述代码为什么这样分层、一次请求会经过哪些环节，以及修改时最容易踩的边界。功能清单见 [features.md](features.md)，并发细节见 [concurrency.md](concurrency.md)。

## 分层

```
app.py                 应用工厂：日志、CORS、蓝图、错误处理、静态托管、后台 worker
  ↓
middleware/            横切关注点：认证、CSRF、限流、IP、Body 校验、访问日志
  ↓
routes/                只做参数解析、鉴权装饰器、调用 service、组装响应
  ↓
services/              业务编排：容器、镜像、网络、FRP、仓库、运行态设置
  ↓
infra/ + utils/        Docker 客户端、持久化、端口、路径、告警、摘要等基础设施
```

约定：

- `routes/` 不直接调用 Docker SDK，业务失败用 `ContainerServiceError` 表达，由 `app.py` 统一转 JSON。
- `services/` 不读 `request`，需要请求上下文的信息（来源 IP、操作者）由路由显式传入。
- `utils/` 是可以独立单测的纯逻辑或文件/系统封装，不反向依赖 `routes/`。
- 所有对外响应经 `core/responses.py` 产出 `{code, msg, data}`。

## 启动顺序

`create_app()` 依次完成：

1. 解析静态目录（`ENABLE_WEBUI` 决定是否托管）并校验 `.moegate-build.json`
2. 配置 CORS、日志
3. `services.runtime_store.restore_persisted()` 恢复运行态设置（有文件时覆盖 `.env` 同名字段）
4. 注册请求 ID、健康检查、指标、WebUI Basic 认证、事件总线、蓝图、错误处理
5. 静态路由兜底（SPA history fallback）
6. 非 reloader 父进程时启动容器 reconcile worker

首次启动时 `config/credentials.py` 会在导入配置阶段补齐 `API_KEY` / `API_SESSION_SECRET`，写入 `ALLOWED_BASE_DIR/.moegate/credentials.json` 并打印 banner。

## 一次 API 请求

以 `POST /api/v1/containers` 为例：

1. `before_request` 生成/清洗 `X-Request-Id`，记录起始时间
2. WebUI Basic（可选）→ 认证（`X-API-Key` 或 Session Cookie）→ CSRF（Cookie 模式）→ 限流 → JSON 校验
3. 路由调用 `services.container.lifecycle.start_container`
4. 服务层做路径白名单、配额预留、端口/网络分配、Docker 调用、镜像登记，成功后发布 `container.created` 事件（FRP 自动注册）
5. `after_request` 写入安全响应头与访问日志，回写 `X-Request-Id`

SSE 接口（构建、拉取、日志跟随）走 `core/sse_helpers.py`，统一 `event: log|error|result` 格式与超时/行数上限。

## 状态与并发

| 状态 | 位置 | 生命周期 |
|------|------|----------|
| 容器缓存 / 销毁任务 | 进程内 | 重启丢失，可从 Docker 重建 |
| 到期时间 / 续期次数 | Docker labels + `.moegate/lifecycle.json` | 跨重启恢复 |
| 运行态设置 | `config` + `.moegate/runtime_settings.json` | 跨重启恢复，多 worker 共享 |
| 受管镜像 | `runtime/managed-images.json` | 跨重启保留 |
| 取证映射 / 配额 | `.moegate/captures.json`、`quota_reservations.json` | 跨重启保留 |
| 会话吊销 epoch | 进程内 | 多副本需分别 `logout-all` |

- Gunicorn 建议 `-w 1`：到期调度、限流、会话吊销都是进程内状态。
- 多实例共享 `ALLOWED_BASE_DIR` 时用文件锁协调容器名额（`ENABLE_SHARED_QUOTA`）。
- 容器操作使用按容器/项目的锁，避免“删除中又被续期”。

## 错误模型

- `ContainerServiceError(message, code)`：业务错误，路由/服务层抛出，统一转 JSON。
- `InvalidPathError` 等校验异常：路由层捕获后返回 400。
- `HTTPException`：`/api/*` 路径统一返回 JSON（401/403/405/413 等），非 API 路径保留框架默认页。
- 未捕获异常：记录堆栈，返回 500「服务器内部错误」，不泄露细节。

响应示例：

```json
{"code": 404, "msg": "容器不存在", "data": null}
```

## 日志

- `moegate.access`：逐请求 method/path/status/耗时/来源 IP/request_id；健康检查与静态资源不记录。
- `moegate.audit`：证据访问（日志、pcap）与配置变更；可经 `AUDIT_LOG_FILE` 独立落盘。
- `LOG_FORMAT=json` 输出结构化字段，便于 Loki/ELK 采集。
- 所有日志经过控制字符清洗与换行转义，避免日志伪造。

## 配置

- 唯一入口 `config/settings.py::AppConfig`，启动即校验（端口范围、配额、密钥强度、路径存在性、FRP/取证组合约束）。
- 运行态可变字段集中在 `services/runtime_store.RUNTIME_FIELDS`，只有白名单字段能通过 API 热更新。
- 生产模式拒绝过短、含示例特征词（按分隔符切词比对，避免误伤随机密钥）或字符多样性不足的密钥。
- `.env.example` 是完整模板；`.env` 不入库。

## 前端

```
src/api/client.js       fetch 封装、CSRF、超时、401 回调、错误归一化
src/stores/             Pinia：容器、镜像、网络、FRP、系统、设置、认证、UI
src/composables/        页面逻辑：标签导航、各页面 actions、弹窗协调
src/components/tabs/    七个页面容器
src/components/**       表单、详情、日志、取证、图表等
src/utils/format.js     无框架依赖的纯函数（Node 原生测试）
```

- 组件只负责展示与事件，数据请求集中在 store/composable，避免同一接口多处实现。
- 登录态只存在 HttpOnly Cookie 中；前端不持久化 API Key。
- 顶栏健康状态由 `/status` 驱动；配置页集中读取运行态设置，避免散落在各弹窗。
- 页面内容包在 `ErrorBoundary` 内，单个页面渲染异常不会导致整页白屏。

## 扩展点

| 需求 | 改动位置 |
|------|----------|
| 新增 API | `routes/` 加蓝图 → `routes/__init__.py` 注册 → 对应的 `docs/api-*.md` |
| 新增运行态配置 | `AppConfig` 字段 → `RUNTIME_FIELDS` → `utils/*_settings.py` → 路由 → 配置页 |
| 新增容器创建模式 | `services/container/lifecycle.py` 分派 → `single_container.py` / `compose.py` |
| 新增告警渠道 | `utils/alerts.py` 的发送适配 → 配置页测试按钮 |
| 新增 WebUI 页面 | `components/tabs/` → `useAppShell` 的 `TABS` / loader / 组件映射 |
