# 认证

基础路径为 `/api/v1`。除探活端点外，所有 `/api/v1/*` 接口均需认证。

## 两种方式

二选一，权限等效：

| 方式 | 适用场景 | 说明 |
|------|----------|------|
| **Header** | curl、自动化脚本 | 请求头携带 `X-API-Key` |
| **Cookie** | WebUI | 登录后写入 HttpOnly Session Cookie，API Key 不进入 JavaScript |

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/auth/login` | 使用 `{"api_key": "..."}` 登录，写入 Session Cookie |
| `POST` | `/api/v1/auth/login-ticket` | 签发一次性登录票（需鉴权）；返回 `ticket` / `login_url`（默认 60s）；WebUI「配置 → 会话安全」也可签发 |
| `POST` | `/api/v1/auth/exchange-ticket` | 用 `{"ticket"}` 兑换 Session Cookie（一次性，勿把 API Key 放进 GET） |
| `POST` | `/api/v1/auth/logout` | 退出登录：清 Cookie **并在服务端吊销该会话** |
| `DELETE` | `/api/v1/auth/session` | 吊销当前会话（等价带鉴权的 logout） |
| `POST` | `/api/v1/auth/logout-all` | 吊销全部已签发会话（需鉴权；轮换 API Key 后使用） |
| `POST` | `/api/v1/auth/change-password` | 轮换 API Key：`{"current_api_key","new_api_key"}`；成功后吊销全部会话 |
| `GET` | `/api/v1/auth/session` | 查询当前登录状态 |
| `GET` | `/api/v1/paths` | 列出 `ALLOWED_BASE_DIR` 子目录（`?path=` 进入子路径，`?q=` 按名称搜索） |

## 一键登录链接

```bash
# 1) 用 API Key 签发一次性票（默认 60s）
curl -sS -X POST "http://moegate:8080/api/v1/auth/login-ticket" \
  -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"panel_base":"http://moegate:8080"}'

# 2) 打开返回的 login_url（形如 http://moegate:8080/?ticket=...）

# 前端会 POST /auth/exchange-ticket，写入 HttpOnly Session，并立刻清掉 URL 中的 ticket
```

**禁止**把 `api_key` 放进 URL；ticket 一次性、短时有效，兑换后立即作废。

## 错误语义

`POST /auth/login` 的 `api_key` 为空或纯空白时返回 **400**（参数错误，不计入认证失败次数）；密钥不匹配返回 **401** 并按 IP 累计失败次数。

## 会话吊销

Session Cookie 是无状态签名串，仅清浏览器 Cookie **不会**让已泄露的 Cookie 失效。`logout` / `DELETE /auth/session` 会在服务端吊销当前会话，`logout-all` 直接作废所有已签发会话。吊销记录仅在当前进程内生效，多实例部署需对每个副本调用 `logout-all`（或重启）。

## CSRF

Cookie 模式下，变更类请求（POST/PUT/PATCH/DELETE）还须携带 `X-CSRF-Token` 请求头（与 `moegate_csrf` Cookie 值一致）。使用 `X-API-Key` 的脚本调用不受 CSRF 约束。详见 [SECURITY.md](SECURITY.md)。

`GET /api/v1/auth/session` 与 `POST /api/v1/auth/login` 成功时，响应 `data.csrf_token` 与 `moegate_csrf` Cookie 可用于后续变更请求。

## 调用者身份（可选）

配置 `MOEGATE_NODE_SECRET` 后，请求还需携带 HMAC 签名的 `X-MoeGate-*` 头，用于确定靶机归属。协议、校验顺序与开关见 [identity.md](identity.md)。
