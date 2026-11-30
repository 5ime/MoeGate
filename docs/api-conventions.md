# 响应格式与请求头

## 响应格式

成功与失败均返回 JSON：

```json
{"code": 200, "msg": "说明", "data": {}}
```

- `code`：HTTP 状态码（与响应状态一致）
- `msg`：人类可读说明
- `data`：业务数据（部分接口可为 `null` 或省略）

`/api/*` 路径下的 4xx/5xx（含 401、403、405、413）统一返回上述 JSON，不会退回 HTML 错误页，便于脚本稳定解析。

## 请求头（可选）

| 请求头 | 说明 |
|--------|------|
| `X-User-Id` / `X-Operator-Id` | 仅作展示：写入 label `moegate.created_by`，不参与任何权限判断（归属见 [identity.md](identity.md)） |
| `X-Request-Id` | 客户端可传入；未提供时服务端自动生成并回写响应头 |

## 探活与监控

| 方法 | 路径 | 认证 | 说明 |
|------|------|------|------|
| `GET` | `/healthz` | 无 | Liveness 探针，仅返回 HTTP 200/503 |
| `GET` | `/metrics` | `X-Metrics-Token` | Prometheus 抓取；端点可见条件为 `ENABLE_PUBLIC_METRICS=true` 或已配置 `METRICS_TOKEN`，访问时 token 必填 |
| `GET` | `/api/v1/metrics` | 是 | WebUI 用 Prometheus 文本指标（API Key / Session） |

## 通用状态码

| 状态码 | 场景 |
|--------|------|
| `400` | 参数缺失或格式错误、路径不在 `ALLOWED_BASE_DIR` 内 |
| `401` | 缺少或错误的认证信息；启用身份后还含签名无效 |
| `403` | IP 白名单拒绝、来源 IP 被拒、CSRF 校验失败、FRP 未启用时的变更请求 |
| `404` | 容器/镜像/网络不存在；**或不属于当前调用者**（不泄露存在性） |
| `429` | 容器数量或续期次数超限、限流、SSE 并发超限（带 `Retry-After`） |
| `503` | Docker 不可用、FRP 健康检查 `overall_ok=false` |
