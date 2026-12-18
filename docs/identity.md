# 调用者身份与归属隔离

API 调用方用共享密钥签名声明自己是谁，MoeGate 据此决定哪台靶机归谁。
不配置时不做归属隔离：单密钥、所有容器可见。

## 协议

调用方持有共享密钥 `MOEGATE_NODE_SECRET`，每个请求带四个头：

```
X-MoeGate-User:  alice
X-MoeGate-Realm: contest-2026      # 可选，默认 default
X-MoeGate-Ts:    1733000000        # Unix 秒
X-MoeGate-Sign:  <hex>
```

签名内容固定为三行（\n 分隔），顺序不能变：

```
hex(hmac_sha256(secret, f"{user}\n{realm}\n{ts}"))
```

校验顺序：

1. `user` / `realm` 必须匹配 `^[A-Za-z0-9_.@:-]{1,64}$`（它们会进容器标签和审计日志）；
2. `ts` 是数字且与当前时间相差不超过 300 秒；
3. 签名用常量时间比较。

任一不通过 → `401`，文案是「缺少可验证的调用者身份」。API Key 仍需先通过，身份是在认证**之后**叠加的一层。

## 归属

创建容器时把验签身份写进标签：

```
moegate.owner = "{realm}/{user}"
```

之后所有判定只认这个标签：

| 操作 | 行为 |
|------|------|
| `GET /containers` | 只返回自己的靶机（响应里 `scoped: true`） |
| 详情 / 续期 / 删除 / 重启 / 取证开启停止 / pcap 下载 | 不是自己的按 `404` 处理，不泄露存在性 |
| Compose 项目级操作 | 项目内任一容器不属于自己 → 整体拒绝 |
| `moegate.created_by` | 仅供展示与告警，**不作为权限依据** |

没有 `moegate.owner` 标签的老容器不属于任何人，任何调用者都无法接手；需要时用管理员身份操作或删除后重新下发。

## 开关

| 变量 | 默认 | 说明 |
|------|------|------|
| `MOEGATE_NODE_SECRET` | 空 | 留空 = 不做归属隔离，行为与旧版本一致 |
| `MOEGATE_REQUIRE_IDENTITY` | `true` | 是否拒绝未签名的 API Key 直调；WebUI Cookie 会话始终按管理员放行 |
| `MOEGATE_ENFORCE_OWNERSHIP` | `true` | 是否按归属过滤；置 `false` 时只记录身份、不做隔离 |

## 调用方

以 Python 为例：

```python
from hmac import new as hmac_new
from hashlib import sha256
import time

def identity_headers(secret, user, realm="default"):
    ts = str(int(time.time()))
    sign = hmac_new(secret.encode(), f"{user}\n{realm}\n{ts}".encode(), sha256).hexdigest()
    return {"X-MoeGate-User": user, "X-MoeGate-Realm": realm,
            "X-MoeGate-Ts": ts, "X-MoeGate-Sign": sign}
```

`middleware.identity.signing_headers()` 是同一份实现。

## 与其他机制的关系

- **配额不变**：`MAX_CONTAINERS` 仍是整机总量上限；身份只决定「谁能看到/动哪些」。按选手 / 队伍 / realm 的配额由**对接平台**在创建前控制，不在节点内按身份切分。
- **限流不变**：按来源 IP 计，与身份正交。
- **审计增强**：`moegate.audit` 每行多出 `who` 与 `realm`。
