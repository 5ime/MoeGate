# FRP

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
