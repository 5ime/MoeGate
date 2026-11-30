# 参与开发

本文档面向要改代码的人。部署与使用见 [README.md](README.md)。

## 环境

- Python 3.11（与镜像一致）
- Node.js 22（构建 WebUI）
- Docker Engine 20.10+（跑容器相关功能）

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cd frontend && npm ci && cd ..

cp .env.example .env               # 按需修改；测试本身不依赖 .env
make test                          # 后端
make build-webui                   # 前端构建到 static/
```

也可以不用 Makefile，直接执行：

```bash
pytest -q
ruff check app.py config core infra middleware routes services utils tests
cd frontend && npm test && npm run build
```

## 代码约定

- 分层边界见 [docs/architecture.md](docs/architecture.md)：路由不碰 Docker SDK，服务层不读 `request`。
- 新增接口必须同时更新对应的 `docs/api-*.md`；新增运行态配置要进 `RUNTIME_FIELDS` 白名单并同步 `.env.example`。
- 对外错误统一抛 `ContainerServiceError` 或返回 `core/responses.py` 的 `error()`，不要手写 `jsonify`。
- 日志用 `%s` 惰性格式化；用户可控内容不要直接拼进日志行。
- 前端数据请求集中在 `stores/` / `composables/`，组件里不直接 `fetch`；纯函数放 `src/utils/` 并补 Node 测试。
- Python 风格以 `ruff` 配置为准（E/F/I/W，行宽 120）；不强制全库 reformat，改动文件保持整洁即可。

## 测试要求

- 修 bug：先补能复现的用例，再改实现。
- 新功能：至少覆盖成功路径 + 一个失败/边界路径。
- 涉及权限、路径、Compose 解析、取证生命周期时，优先复用 `tests/` 下已有的 fixture 和 mock。
- 提交前本地全量跑：

```bash
pytest -q
ruff check app.py config core infra middleware routes services utils tests
```

## 提交与 PR

- 提交信息用 `type(scope): summary`，例如 `fix(compose): keep flag for single service`。
- 一个 PR 只做一件事；重构与行为变更分开，便于 review。
- PR 描述写清：改了什么、为什么、怎么验证、有什么风险/回滚方式。
- 不要提交 `.env`、`credentials.json`、`containers/`、`runtime/`、日志与构建缓存。
- CI 会跑前端测试/构建、后端 ruff/pytest、pip-audit/bandit、Docker 构建与冒烟；失败先看日志再重跑。

## 文档

| 改动 | 需要同步 |
|------|----------|
| 新接口 / 参数 | `docs/api-*.md`（按资源分页，索引在 `docs/api.md`） |
| 新环境变量 | `.env.example`、`docs/deploy.md` |
| 新页面 / 交互 | `README.md` 的 WebUI 段、`docs/features.md` |
| 架构或并发约定 | `docs/architecture.md`、`docs/concurrency.md` |

## 安全问题

不要开公开 issue。请通过仓库 Security 页面或邮件私下联系维护者，说明影响范围与复现方式；修复发布前请不要公开细节。
