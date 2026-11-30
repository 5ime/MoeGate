# API 文档

基础路径为 `/api/v1`。除探活端点外，所有 `/api/v1/*` 接口均需认证。

## 目录

| 页面 | 内容 |
|------|------|
| [认证](api-auth.md) | 两种认证方式、登录票、Session 吊销、CSRF |
| [响应与请求头](api-conventions.md) | 统一响应格式、可选请求头、探活与监控 |
| [容器](api-containers.md) | 创建/列表/详情/续期/删除、Compose 项目、日志、流量取证 |
| [镜像](api-images.md) | 受管镜像列表、拉取、删除与清理 |
| [网络](api-networks.md) | 受管网络增删改查 |
| [FRP](api-frp.md) | 代理管理与配置读改写 |
| [系统](api-system.md) | 状态、运行时设置、配置导入导出、私有仓库、告警 |
| [创建参数](api-create.md) | `POST /containers` 的全部字段、FLAG 模式与响应说明 |
