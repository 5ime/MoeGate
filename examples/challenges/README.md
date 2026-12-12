# 动态靶机场景模板

空壳示例，只演示 MoeGate 创建路径与 FLAG/tag 约定，无题目逻辑。

| 模板 | 场景 |
|------|------|
| [dockerfile-flag](./dockerfile-flag) | 单 Dockerfile + FLAG；可用 API `tag` 做构建复用 |
| [compose-explicit-image](./compose-explicit-image) | 单 service Compose + `build` + **显式 `image:`**（推荐） |
| [compose-shared-flag](./compose-shared-flag) | 双 service 共享 FLAG（模式 3）；未写 `image:`，走路径+service 派生 tag |

拷入 `ALLOWED_BASE_DIR` 后创建。Compose 类模板的 `path` 指向其 `docker/` 目录。

```bash
# 1) Dockerfile + tag 复用
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path":"/var/containers/dockerfile-flag","tag":"demo/dockerfile-flag:v1","env":{"FLAG":"flag{demo}"},"max_time":3600}'

# 2) 显式 image
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path":"/var/containers/compose-explicit-image/docker","env":{"FLAG":"flag{demo}"},"max_time":3600}'

# 3) 多 service 共享 FLAG
curl -s -X POST http://localhost:8080/api/v1/containers \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d '{"path":"/var/containers/compose-shared-flag/docker","env":{"FLAG":"flag{demo}"},"max_time":3600}'
```
