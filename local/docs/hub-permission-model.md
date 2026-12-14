# Hub 权限模型（全站 + 技能市场）

> 目标：一套可配置的成熟权限体系；组织技能市场在该体系下按「能力 + 所有权 + 安装态」运作。

## 三层模型

| 层 | 存什么 | 决定什么 |
|---|---|---|
| **Capability（RBAC 角色）** | `hub_rbac_roles.permissions_json` | 你在本租户「能不能尝试」某类动作 |
| **Ownership（资源归属）** | `hub_org_skills.owner_user_id` | 对**这一条**货架技能能否发版/下架/删除 |
| **Install state（个人副本）** | `hub_org_skill_installs` | 安装 / 升级 / 卸载 / 钉版本（只影响自己） |

Hub **admin**（`is_admin` / `*`）为 break-glass，可代管一切（平台超管，不挂靠业务组织）。

组织管理员（`hub_org_members.member_role=admin`）具备**本组织**技能运营与成员/RBAC 管理；`org_skill:manage` 亦按所属组织作用域生效。

技能可见性：`personal` / `org` / `platform`（原 `public` 已改名；仅超管可写 `platform`）。

官方技能可按组织授权：`hub_skill_org_grants`（有授权行则仅授权组织成员进入 `allowed_skills`）。

实现入口：`qwenpaw.hub.authz`（决策）+ `qwenpaw.hub.rbac`（角色配置）。详见 [`Hub多租户权限改造方案.md`](./Hub多租户权限改造方案.md)。

## 组织技能动作矩阵

| 动作 | 需要 |
|---|---|
| 浏览货架 | 登录成员 |
| 新建上架 | `org_skill:publish` |
| 发新版本（同名更新） | **owner** + `org_skill:publish`（或 admin） |
| 下架 / 重新上架 / 改可见性 | **owner** + publish，或 `org_skill:manage` |
| 精选 / 改分类 | `org_skill:manage`（或 admin） |
| 删除货架项 | **owner** + publish，或 manage/admin |
| 安装 / 有新版则更新 | 任意成员（对自己的 runtime） |
| 卸载 / 钉版本 | 已安装的本人 |
| 分享 | **owner**（或 admin / manage）：复制组织内分享文案；可选改为公开 |

API 列表/详情会返回 `capabilities`，Console 按 flags 显隐按钮。详情页「分享」调用 `POST /api/hub/org-skills/{id}/share`。

## 与知识库、对话工具的关系

- 知识库用同一套 `AuthzContext`：`org_kb:use|write|manage`（`org_kb/routes.py`）。
- 可见性：`personal`（仅创建者）/ `org`（业务 `org_id` 成员）/ `platform`（全平台有 KB 权限者）。
- 系统种子库（口径/案例/模板/客户）为 **platform 共享模板**（空 `org_id`）；组织自建库请带 `org_id`。
- 对话工具另需 `tool:use:org_skill_*` / `tool:use:kb_search`，在「访问控制」里与能力权限一起勾选。
- 官方专项 Skill 用 `skill:use:<name>` 或 `skill:use:*`。

## 审计

发布/改版、运营改动、分享、删除，以及知识库 create/delete/授权/导出等管理动作写入 `hub_audit_events`（`authz.record_authz_event` → `HubOperationsStore`）。admin 代操作会在 detail 里带 `via_admin`。

## 管理员怎么配

Console → Hub 治理 → 访问控制：

1. 给顾问发版：勾选 **org_skill:publish**（+ 需要的 `tool:use:org_skill_*`）。
2. 给业务运营：再勾选 **org_skill:manage**。
3. 不要用 manage 代替「每个人只能改自己的技能」——那是 ownership 层的事。

## API 形态（鉴权 vs 展示）

| 用途 | 接口 | 调用时机 |
|------|------|----------|
| 写操作强制鉴权 | 各业务 API 内 `AuthzContext` + `org_skill_allowed` / `org_kb_allowed` | **每次** POST/PATCH/DELETE |
| 会话级展示（菜单/功能开关） | 扩展 `GET /api/hub/me/entitlements` 或 `…/console-profile`（`nav` + `features`） | 登录后一次；角色变更后再拉 |
| 资源级按钮 | 列表/详情里的 `capabilities` | 随列表/详情，**不要**每点一次单独 authorize |
| 可选探测 | `POST /api/hub/authz/check`（只读，调试/BFF） | 非 Console 主路径 |

原则：**前端显隐 ≠ 授权**；不单独建权限微服务。详见 [`Hub控制台与技能市场改造方案.md`](./Hub控制台与技能市场改造方案.md) §4。

## 已落地补充

- `GET /api/hub/me/console-profile`：`nav.mode/show/hide` + `features`（含 `org_governance` / `platform_visibility` / `org_kb_use`）
- 无 `org_kb:use` 时 `nav.hide` 含 `core.knowledge-base`
- 货架 `listing_kind`：`personal` / `org` / `org_official` / `platform_official`
- KB `org_id` 作用域；业务组织配额 `…/orgs/{org_id}/quota-defaults`
- 回滚：`HUB_ORG_SCOPED_ADMIN=0`

## 后续可扩展

- 指定协作者（ReBAC maintainer）
- 按 request_id 关联审计与 HTTP 请求
