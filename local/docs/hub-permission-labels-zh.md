# Hub 权限 / 角色中文对照

产品用语 ↔ 代码 id。后端权威源：`qwenpaw.hub.rbac.catalog`（`PERMISSION_LABELS_ZH` / `ROLE_LABELS_ZH`），也可经 `GET /api/hub/rbac/catalog` 读取。

## 身份层

| 产品用语 | 代码 | 说明 |
|---------|------|------|
| 平台超级管理员 | `hub_users.role=admin` | break-glass；不加入业务组织 |
| 组织管理员 | `hub_org_members.member_role=admin` | 本组织成员 / RBAC / 配额 / 技能运营 |
| 组织成员 | `hub_org_members.member_role=member` | 默认可发组织可见技能 |
| 客户体验账号 | 例 `tzbank` + 自定义角色 `bank_taizhou` | 按角色裁剪技能与导航 |

## RBAC 角色

| 产品用语 | `role_id` | 状态 |
|---------|-----------|------|
| 成员 | `bee.member` | 默认 |
| 受限成员 | `bee.restricted` | 仅对话 |
| 业务管理员 | `bee.operator` | **已弃用**；改用组织管理员 |
| 台州客户体验 | `bank_taizhou` | 自定义 |

## 权限字符串

| 权限 id | 中文 |
|---------|------|
| `chat:use` | 对话 |
| `skill:use` / `skill:use:*` | 使用全部官方技能 |
| `skill:use:<name>` | 使用指定官方技能 |
| `tool:use` / `tool:use:*` | 使用全部可控工具 |
| `tool:use:<name>` | 使用指定工具 |
| `org_skill:publish` | 发布组织技能 |
| `org_skill:manage` | 运营组织技能货架 |
| `org_kb:use` | 检索组织知识库 |
| `org_kb:write` | 写入组织知识库 |
| `org_kb:manage` | 管理组织知识库 |
| `rbac:manage` | 管理角色与配额 |
| `quota:bypass` | 不受日配额限制 |

## 技能可见性 / 货架类型

| 字段 | 值 | 中文 |
|------|----|------|
| `visibility` | `personal` | 仅自己 |
| `visibility` | `org` | 组织内部 |
| `visibility` | `platform` | 全平台（仅超管可写；旧值 `public` 读兼容） |
| `listing_kind` | `personal` | 个人 |
| `listing_kind` | `org` | 组织上架 |
| `listing_kind` | `org_official` | 组织官方（组织管理员） |
| `listing_kind` | `platform_official` | 平台官方（超管） |

## 回滚开关

| 环境变量 | 默认 | 含义 |
|----------|------|------|
| `HUB_ORG_SCOPED_ADMIN` | `1` | `0` 时 manage 退回全局、不校验组织交集 |
