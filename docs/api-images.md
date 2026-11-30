# 镜像

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/images` | 受管镜像列表 |
| `GET` | `/api/v1/images/detail/<ref>` | 镜像详情（支持 `?verbose=true`） |
| `POST` | `/api/v1/images/pull` | 拉取镜像 |
| `POST` | `/api/v1/images/pull/stream` | 拉取镜像（SSE） |
| `DELETE` | `/api/v1/images/<ref>` | 删除镜像（`?force=true` 强制） |
| `POST` | `/api/v1/images/prune` | 清理悬空镜像 |

受管镜像由 MoeGate 在拉取/构建时登记；列表与删除仅针对已登记记录。删除时 `?force=true` 可强制删除仍被引用的镜像。

## 拉取超时

自动拉取有总时长上限 `IMAGE_PULL_TIMEOUT_SEC`（默认 `300` 秒）。仓库不可达时 Docker 客户端可能一直等待，超时后按业务错误返回，而不是让请求挂到调用方 HTTP 超时。

## SSE 流式进度

`POST /api/v1/images/pull/stream` 与容器日志跟随共用事件格式（`log` / `result` / `error`）和并发配额 `SSE_MAX_CONCURRENT_STREAMS`。
