# Hub 控制台与技能市场改造方案

> 日期：2026-11-26  
> 范围：货架可见性/生命周期、技能分类、控制台信息架构与权限呈现  
> 不在本期：Postgres / Redis 迁移（仍按「备份优先、扩容再迁」）

---

## 0. 已落地（本轮小改）

| 项 | 状态 |
|----|------|
| 下架二次确认（详情「下架」→ Modal.confirm） | ✅ 代码已加，需重新 `console` build 后生效 |
| 每日备份 + 3 日滚动 | ✅ `manage.sh backup` / crontab |

---

## 1. 可见性与生命周期（个人 / 组织 / 公开）

### 1.1 现状

- `visibility`：仅 `org` | `public`（无「仅自己可见」的草稿/个人货架）
- `status`：`active` | `delisted`；另有 `deleted_at` 字段但硬删路径未做成「可恢复回收站」
- 默认列表只出 `active`；下架后发布者若不开「含已下架」会误以为丢了
- 发布即上组织货架，缺少「先个人验证再上架」

### 1.2 目标模型（建议）

**可见性 `visibility`（谁可能看见）**

| 值 | 含义 |
|----|------|
| `personal` | 仅 owner（+ admin）可见；不进组织公共货架 |
| `org` | 组织成员可见（当前默认） |
| `public` | 预留对外；本期仍可只做开关与权限，不接公网 |

**货架状态 `status`（上架生命周期）**

| 值 | 含义 | 谁可见 |
|----|------|--------|
| `draft` / 未上架 | 未上架（可用 `personal` 表达，或独立 status） | 仅 owner |
| `active` | 已上架 | 按 visibility |
| `delisted` | 已下架 | owner + manage；列表需显式「含下架」 |
| `deleted` | 软删 | 仅 owner/admin「回收站」；**N 天后**任务物理删 zip + 行 |

推荐实现口径（二选一，方案 A 更贴你原话）：

- **方案 A**：`visibility ∈ {personal, org, public}` + `status ∈ {active, delisted, deleted}`  
  - 「未上架」= `visibility=personal` 且从未/不再对 org 露出；发布默认 `personal`，用户点「上架到组织」→ `org` + `active`
- **方案 B**：保留发布默认 `org`，另加 `listed: bool`；个人草稿用 workspace skill，不进 `hub_org_skills`

**建议采用 A**，统一「市场里的一条记录」生命周期，避免 workspace skill 与市场 skill 双轨更乱。

### 1.3 权限矩阵（增量）

| 动作 | 条件 |
|------|------|
| 创建个人草稿 | `org_skill:publish`；visibility=personal |
| 上架到组织 | owner + publish；personal→org |
| 下架 / 重新上架 | owner + publish，或 manage（**须确认框**） |
| 软删 | owner 或 manage；确认 + 文案写明 N 天可恢复 |
| 恢复软删 | owner 或 manage；在回收站 |
| 物理清理 | 系统定时任务（默认 **7 天**） |
| 精选 / 改分类 | manage（不变） |

### 1.4 工程切片

1. DB：`visibility` 允许 `personal`；`status` 增加 `deleted`（或复用 `deleted_at` + status=deleted）  
2. `list_visible`：非 manage 时，`personal` 仅 `owner_user_id = me`；`deleted` 默认不返回  
3. Console：发布默认「个人」；详情提供「上架到组织 / 下架 / 删除」三态；回收站页或「我的技能」筛选项  
4. Cron：`manage.sh` 或 Hub 内任务扫描 `deleted_at < now-7d` 删 zip + 行并打审计  
5. 工具：`org_skill_publish` 成功文案写清可见性与查看路径  

---

## 2. 技能分类为什么像「默认智能体」——根因与改造

### 2.1 根因（不是上游插件市场分类）

组织技能分类 **刻意对齐汇银声誉管理官方 Skills 业务域**，与早先「多专家 Agent → 合并为通用智能体 + 专项 Skill」同一套词表：

| category | 对应官方能力（示例） |
|----------|----------------------|
| koujing | koujing-xiezhuan 口径撰写 |
| yuqing | yuqing-yanpan / yuqing-baogao |
| appeal | shensu-chegao |
| report | yuqing-baogao 等报告类 |
| drill | yanlian-jiaoben |
| data | shuju-chuli |
| other | 兜底（如八字运势只能进 other） |

来源：`local/official_skills/` + `ORG_SKILL_CATEGORY_OPTIONS` / `org_skills` 校验白名单。  
**问题**：用户自建技能（运势、银行日报模板、通用工具）被硬塞进「口径/舆情/申诉…」或全部掉进「其他」，货架筛选对业务顾问有用、对个人创作几乎无用；且 UI 上未说明「这是业务域标签，不是 Agent 类型」。

### 2.2 分类改造建议

**短期（低成本）**

- 文案：筛选项改称「业务域」而非「分类」；发布页提示「可与官方专项对齐，也可选其他」  
- 增补通用域：`tools`（工具脚本）、`content`（文案/创意）、`ops`（运维/办公）、`finance`（金融材料）等，**不必**再绑官方 skill 名  
- 发布默认 `other` 或让模型/表单必选，避免全员 other 无结构  

**中期**

- 分类与官方 Skills **解耦**：官方 skill 用 `tags: official, koujing`；市场用独立 taxonomy  
- 支持多标签（tags[]），主分类只保留 5～8 个粗类  

**不建议**：继续用「已下线专家 Agent 名字」当唯一分类轴。

---

## 3. 控制台页面与权限审视（框架原生感）

### 3.1 信息架构问题（现状体感）

侧栏大量沿用 QwenPaw 原生产品面，顾问/成员日常只需要其中一小撮：

| 区域 | 典型入口 | 对汇银顾问 | 问题 |
|------|----------|------------|------|
| 对话 | Chat / 专项能力 | ⭐ 核心 | 已改体验；市场入口仍易找错 Tab |
| 扩展 | 市场（Apps/插件/技能/社区） | 技能有用；Apps/社区噪音大 | 英文/原厂命名；技能曾非默认落地页（已改默认进组织技能） |
| 知识库 | Knowledge Base | 有用 | 与 org_kb 权限、类型 koujing 再次绑业务词 |
| 控制 | Channels / Sessions / Cron / Heartbeat | 少数运维 | 成员也可见，易吓到 |
| 智能体 | Skills / Tools / MCP / ACP / Config / Stats | 进阶 | 「Skills」与「组织技能市场」双轨难懂 |
| 设置 | Models / Agents / Skill Pool / Security / Debug / Backups… | 管理员为主 | 无按角色裁剪；Debug/Backups 对成员无意义 |

权限上：RBAC 管的是 **能力**（`org_skill:publish` 等），**菜单仍几乎全员同一套** → 「能点开但一堆原厂字段 / 或点了 403」的草台感。

### 3.2 字段与文案

- 市场详情混用英文 slug、visibility_key、cap_* 内部 stats（已有隐藏列表，仍需继续收敛）  
- 货架管理条：分类 / 可见性 / 精选 / 下架挤在一行小 Select，无说明  
- Hub 治理「访问控制」权限勾选粒度过细（框架 + 自研混杂），顾问管理员难扫读  

### 3.3 改造原则（IA）

1. **角色导航**：`bee.member` 默认只保留 对话 | 技能市场 | 知识库 | 文件 |（可选）设置-模型；其余进「高级 / 开发者」折叠或仅 admin  
2. **双轨合并叙事**：工作区 Skills =「已安装到本机的能力」；市场 =「组织货架」；避免两个都叫 Skills 却不同页  
3. **中文产品层**：扩展/社区/ACP 等对内测可隐藏或改名  
4. **危险操作**：下架 / 删除 / 公开 一律确认（下架已做）  

### 3.4 权限呈现

- 按角色预设「顾问成员 / 业务运营 / 超管」三套菜单 + 权限包（已有 roster，补 UI 裁剪）  
- 按钮级：继续用 `capabilities`；无权限不展示，而不是展示后失败  
- 文档：在测试手册中加「成员看不到哪些菜单」预期表  

---

## 4. 权限体系 API：要不要「专门鉴权接口」？

### 4.1 结论（先说清楚）

| 场景 | 要不要调权限 API | 怎么做 |
|------|------------------|--------|
| **写操作**（发布/下架/删除/改可见性/安装…） | **必须服务端鉴权** | 每个业务 API 内用同一套 `AuthzContext` 判定；失败 403 + 审计。**不要**信任前端「藏按钮」 |
| **渲染菜单 / 整页** | **要一次会话级画像** | 登录后拉 `GET /api/hub/me/console-profile`（新建，见下）；前端按 `nav` / `features` 裁剪侧栏与路由 |
| **渲染某条技能上的按钮** | **不要每次点都问** | 列表/详情响应里带 `capabilities`（已有）；前端只读 flags 显隐 |
| **独立「权限微服务 / 每次动作先调 authorize」** | **不建议** | 多一跳、难事务、易与业务 API 不一致；鉴权应是业务 handler 内的函数调用 |

一句话：**鉴权是服务端强制；展示是服务端下发的声明（profile + capabilities）；前端永不做唯一门禁。**

### 4.2 现状（已有，可演进）

```
登录 Token
  → GET /api/hub/me/entitlements     # 全局 permissions / roles / allowed_skills / tools
  → GET /api/hub/org-skills          # 每条附带 capabilities（can_delist / can_feature…）
  → POST/PATCH/DELETE …              # 路由内 org_skill_allowed(...)，禁止仅靠前端
```

缺口：

1. **没有「导航/功能开关」契约** → 侧栏仍全员同一套原厂菜单  
2. entitlements 偏 RBAC 原始权限串，Console 要自己猜「有 publish 是否显示发布按钮」  
3. 部分页面仍可能「按钮可见 → 点了才 403」

### 4.3 推荐 API 形态（加进改造，不必新服务）

仍挂在 Hub Control（`/api/hub/...`），同一鉴权中间件 `require_user`。

#### A. 会话画像（渲染用，低频）

`GET /api/hub/me/console-profile`

```json
{
  "user_id": "...",
  "username": "dengshan",
  "roles": ["bee.member"],
  "is_hub_admin": false,
  "nav": {
    "show": ["chat", "market.skills", "knowledge", "files", "settings.models"],
    "hide": ["control.*", "debug", "community", "market.apps", "market.plugins"],
    "advanced_collapsed": true
  },
  "features": {
    "org_skill_publish": true,
    "org_skill_manage": false,
    "org_kb_write": true,
    "hub_governance": false
  },
  "permissions": ["chat:use", "org_skill:publish", "..."]
}
```

- 登录后 / 切角色后拉一次；可与现有 `me/entitlements` **合并扩展**（优先扩展，避免两套真相）  
- Console：`menuRegistry` / 路由守卫只认 `nav.show`；未知项默认对非 admin 隐藏  

#### B. 资源能力（列表/详情用，随业务响应）

保持并强化：

```json
"capabilities": {
  "is_owner": true,
  "can_update_version": true,
  "can_delist": true,
  "can_relist": false,
  "can_feature": false,
  "can_share": true,
  "can_install": true,
  "can_delete_listing": true
}
```

personal / deleted 状态落地后，能力里补 `can_list_to_org`、`can_restore` 等。

#### C. 动作鉴权（写路径，每次触发）

**不**单独提供 `POST /api/hub/authorize { action }` 给前端当闸门。  
模式固定为：

```text
客户端 → PATCH /api/hub/org-skills/{id}/ops { status: delisted }
         ├─ require_user（Token）
         ├─ AuthzContext ← rbac.entitlements
         ├─ org_skill_allowed(DELIST, owner=…)
         ├─ 业务落库
         └─ hub_audit_events
```

若未来要给外部系统做细粒度探测，可加只读：

`POST /api/hub/authz/check` `{ "resource_type", "resource_id", "action" } → { "allowed": bool }`  

仅用于调试/BFF，**Console 主路径不用**。

### 4.4 前后端职责

| 层 | 职责 |
|----|------|
| Hub API | 唯一真相：RBAC + ownership + install；拒绝未授权写；返回 profile / capabilities |
| Console | 用 profile 裁菜单；用 capabilities 裁按钮；危险操作二次确认 |
| Agent 工具 | 同样走 Hub 权限（`tool:use:org_skill_*` + publish 等），禁止绕过 HTTP 直写 DB |

### 4.5 与「个人/组织/公开」的衔接

- `list_visible` 按 visibility 过滤 = **数据面授权**（看不见就没有详情）  
- `capabilities` = **操作面授权**（看得见但未必能下架/精选）  
- `console-profile.nav` = **产品面授权**（整页都不给进）  

三层都要，缺一就会出现「有菜单无数据」或「有数据乱按钮」。

---

## 5. 分期与优先级

| 优先级 | 项 | 预估 |
|--------|----|------|
| P0 | 下架确认 | ✅ 已做，console 已 build |
| P0 | 可见性 personal + 发布默认个人 +「上架到组织」 | 中 |
| P0 | 软删 + 7 天清理任务 | 中 |
| P0 | **扩展 `me/entitlements` → console-profile（nav + features）** | 中 |
| P1 | 成员侧栏/路由按 profile 裁剪 | 中（依赖上一行） |
| P1 | 分类与官方 Skills 解耦 / 增补通用域 + 文案 | 小～中 |
| P1 | 写接口统一 `_authz` + 审计补全（删/个人上架） | 小 |
| P2 | 「我的技能」页（个人+下架+回收站） | 中 |
| P2 | 可选只读 `authz/check`（调试用） | 小 |
| P2 | 详情字段中文化与运营区改版 | 小 |
| 以后 | Postgres / Redis | 明确不做，直到多副本 |

---

## 6. 验收要点（改造后）

1. 新发布技能默认仅自己在「我的 / 个人」可见；组织货架无  
2. 「上架到组织」后同事可见；「下架」须确认，下架后默认货架无  
3. 「删除」进回收站，7 天内可恢复，之后 zip 与记录清除并有审计  
4. 分类不再让用户以为「必须选一个官方专家类型」；八字类可落在合理通用域  
5. `dengshan` 类成员登录后侧栏无 Debug/Cron/社区等噪音（或折进高级）  
6. 无 publish 时看不到「发布」；无 manage 时看不到「精选」；伪造请求写接口仍 403  
7. 登录后一次 profile 即可决定菜单；刷新权限后重新拉 profile 菜单立刻变  

---

## 7. 相关文档

- 权限细则：[`hub-permission-model.md`](./hub-permission-model.md)（将同步「API 形态」短节）  
- 测试手册：[`Hub迭代功能说明与测试手册.md`](./Hub迭代功能说明与测试手册.md)  
- 备份：`./local/scripts/manage.sh backup` / `install-backup-cron`
