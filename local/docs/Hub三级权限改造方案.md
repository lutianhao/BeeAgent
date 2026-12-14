# Hub 三级权限改造方案

> **【已废弃 / 历史方案】** 本文描述改造前的冲突与分阶段计划，**不再作为实现真相**。  
> 请改读：[`Hub多租户权限改造方案.md`](./Hub多租户权限改造方案.md)（已落地现状与进度）、[`hub-permission-model.md`](./hub-permission-model.md)、[`hub-permission-labels-zh.md`](./hub-permission-labels-zh.md)。  
> 下文全文保留作考古对照；文中「卡点 / 待建设」多数已在多租户方案中闭环。

> 对照文档：《小蜜蜂 Hub 权限体系与用户结构说明》（2026-12-08 更新版）  
> 对照代码：QwenPaw Hub `auth` / `authz` / `rbac` / `organizations` / `org_skills` / `org_kb`  
> 结论（历史）：**可以改**；多数「待建设」不是小改配置，而是要把「Hub 全局能力」收成「平台级 / 组织级」两套边界。

---

## 0. 一句话结论

- **已落地部分**（三层门禁、角色↔组织双轴、组织技能按 `org_id` 过滤、admin 无组织、客户角色逐项放开）与当前实现**大体同向**，多数是运营对齐与规则收紧，不是推倒重来。
- **第七章目标形态**（历史卡点列表，多数已解）：`hub_users.role` 仍是二元超管 + `member_role=admin`；`bee.operator` 已弃用；`org_skill:manage` 按组织作用域；`visibility=platform` 仅超管；KB/配额已有业务组织维度。
- 建议（历史）：按 **P0 → P1 → P2 → P3** 推进；实际进度见多租户方案 §11。

---

## 1. 现状 vs 目标对照

| 维度 | 用户文档目标 | 当前实现 | 差距 |
|---|---|---|---|
| 账号身份 | 超级管理员 / 组织管理员 / 成员 | `hub_users.role ∈ {admin,user}` + RBAC 叠加 | **无一级「组织管理员」身份**；组织表里 `member_role=admin` 仅展示 |
| 角色能力 | 成员 / 组织管理员 / 客户定制角色 | `bee.member` / `bee.operator` / `bee.restricted` + `custom_roles` | `bee.operator` 是 **Hub 全局**运营权，不是「某组织管理员」 |
| 组织归属 | 汇银 / 台州银行并列，与角色互不推导 | `hub_organizations` + `hub_org_members` 已有；列表按 `viewer_org_ids` 过滤 | 组织 CRUD **仅 Hub admin**；roster **不声明组织成员** |
| 技能可见性 | 个人 / 组织 / **全平台（仅超管发）** | `personal` / `org` / `public` | `public` 可被 owner/manage 通过 share `make_public` 设出，**未强制超管** |
| 官方技能 | 平台官方、可按目标组织授权 | `local/official_skills` + `skill:use:*` 同步进个人 runtime | **与组织货架脱节**；默认成员拿全量 `skill:use:*` |
| 组织技能管理 | 组织管理员管本组织货架 | `org_skill:manage` 可管「任意 listing」，但列表跨组织仍仅 admin | **能力全局、视野半隔离**——管理权未绑 `org_id` |
| 知识库 | 个人 / 组织共享（待建设） | `org_kb:*` + `customer_key`；可见性 `org\|public` | **无业务 `org_id`**；文档也写明未开通组织共享 |
| 配额 | 管理员调额度，归属待确认 | 用户配额 + **Hub 级** `beeagent_rbac_defaults` + `quota:bypass` | **不是按业务组织** |
| 控制台菜单 | 成员 / 运营 / 管理三模式 | `console_profile.nav.mode` 已按 admin / `rbac:manage` / `org_skill:manage` 切 | 组织管理员进不了「本组织治理」，除非给全局 manage / Hub admin |
| 运维源 | 声明式可重复 | `local/hub_rbac/user_sync_roster.yaml` | 只同步 RBAC/官方 skill ACL，**不同步 org 成员与 member_role** |

相关实现入口：

- 决策：`QwenPaw/src/qwenpaw/hub/authz/policy.py`
- 角色目录：`QwenPaw/src/qwenpaw/hub/rbac/catalog.py`
- 组织：`QwenPaw/src/qwenpaw/hub/organizations/`
- 技能货架：`QwenPaw/src/qwenpaw/hub/org_skills/`
- 控制台画像：`QwenPaw/src/qwenpaw/hub/rbac/console_profile.py`
- 运维名单：`local/hub_rbac/user_sync_roster.yaml`

---

## 2. 冲突点与卡点（按严重度）

### 卡点 A — 「三级管理员」与二元 `hub_users.role` 冲突（高）

文档要求在现有组织管理员之上新增**平台超级管理员**，并把当前 `admin` 语义重新拆开：

- 文档第十一章把「当前 admin」写成「汇银组织管理员」，同时又说 admin **不挂靠任何业务组织**——业务叙事与代码身份是拧着的。
- 代码里 `is_admin` 是 break-glass：`*` 权限、跨组织目录、`/admin/*`、治理菜单全开。
- `bee.operator` 名义是「业务管理员」，但权限是 Hub 全局（`org_skill:manage` + `rbac:manage` + `quota:bypass`），且 **RBAC 管理 API 仍要求 `require_admin`**，operator 实际管不了角色后台。

**若不先定身份模型，后续任何「组织管理员可管本组织」都会继续落成全局权限或根本进不了 API。**

建议定稿（改造前提）：

| 身份 | 落点 | 边界 |
|---|---|---|
| 平台超级管理员 | 继续用 `hub_users.role=admin`（或改名 `platform_admin`，过渡期别名） | 全组织、全平台官方技能、系统配置；**不加入业务组织** |
| 组织管理员 | **启用** `hub_org_members.member_role=admin`（主），可选叠加 `bee.org_admin` 能力模板 | 仅本 `org_id` 的成员协助、组织官方技能、本组织 KB/配额 |
| 成员 | `member_role=member` + `bee.member` / 客户角色 | 对话、被授权官方技能、个人/组织可见自建技能 |

> 不要再发明第三套平行的「Hub role=org_admin」；组织级权力应挂在 **membership**，平台级权力挂在 **hub_users.role**。

### 卡点 B — `org_skill:manage` / `bee.operator` 无组织作用域（高）

当前 authz 只看「有没有 manage」，**不看技能的 `org_id` 是否属于调用者组织**。列表虽已按组织过滤，但一旦有 manage 权限，对「自己能看到的任意 listing」可运营；若再误开跨组织列表，就会变成跨租户运营。

目标要求：**组织管理员只能管本组织**。

改造要点：

- `AuthzContext` 增加 `org_ids`、`admin_org_ids`（或请求时注入）。
- `org_skill_allowed` / ops 路由：manage 动作额外校验 `skill.org_id ∈ admin_org_ids`（超管豁免）。
- 逐步弃用「无作用域的 bee.operator」；改为 `bee.org_admin` 模板 + membership。

### 卡点 C — `visibility=public` ≠「全平台可见仅超管」（高）

文档规则：普通用户/组织管理员选「全员可见」必须**强制降为组织内可见**；仅超级管理员可发真正全平台可见。

现状：

- 枚举是 `personal|org|public`，没有独立的 `platform`。
- publish / update / share(`make_public`) 路径允许非超管把可见性打成 `public`。
- 列表对 `public` 行对所有登录用户可见（含跨组织）。

这是**可马上收紧的产品规则**，也是与客户隔离直接相关的缺口。

### 卡点 D — 默认 `bee.member` 过宽（中高）

内置成员权限含 `skill:use:*`、`tool:use:*`、`org_skill:publish`、`org_kb:write`。文档运维建议是：客户逐项放开、内部同事才给成员。

影响：

- 新用户一登录即「全官方技能 + 可发组织技能」，与「平台官方可按组织授权」目标相反。
- 与台州 `bank_taizhou` 的「收紧客户角色」模式不一致，容易在加客户时误绑 `bee.member`。

### 卡点 E — 官方技能通道与组织货架双轨（中）

- **平台官方**：文件系统同步 + RBAC `skill:use`（全平台 catalog，最多按用户 ACL 裁剪）。
- **组织技能**：`hub_org_skills` + `org_id` + visibility。

文档里「为特定客户定制的平台官方技能只对目标组织授权」——今天只能靠**自定义角色逐项 skill:use**，没有「组织 × 官方技能」授权表。若只做市场过滤、不做官方技能组织授权，台州仍可能因角色配错看到不该有的官方 skill。

### 卡点 F — 知识库无业务组织维度（中，可后置）

`org_kb` 的「org」是 Hub 租户语义 + `customer_key`，不是 `hub_organizations.org_id`。文档已标待建设；**不要和 P0/P1 绑死**，否则会拖住管理员体系改造。

### 卡点 G — 配额是 Hub 全局默认（中低，可后置）

「组织配额」目前不存在；`quota:bypass` 也是全局能力。组织管理员调本组织额度需要新表或在 defaults 上加 `org_id`。

### 卡点 H — 运维源不一致（中）

- Console 改角色会被下次 `sync-users` 按 roster 打回。
- 组织成员只在 DB/Console，roster 无 `organizations` / `members` 段。
- 文档快照与 roster 有漂移风险（例如 tzbank：说明第十章写「去掉组织技能管理/发布」，第四节又写可「新建」组织技能，roster 仍含 `org_skill:publish`）。

**改造前必须先统一「tzbank 能否 publish」的产品口径**，再改代码与 roster。

### 卡点 I — 文档内部叙事冲突（低，但要先澄清）

| 议题 | 文档表述 A | 文档表述 B / 代码 |
|---|---|---|
| admin 定位 | 超管、无组织 | 第十一章「当前 admin = 汇银组织管理员」 |
| tzbank 发版 | 可浏览/新建本组织技能 | 第十章去掉发布；roster 仍有 publish |
| 技能市场过滤 | 待建设 | 代码对 `visibility=org` + `org_id` **已过滤**；缺口主要在 `public` 与历史空 `org_id` |

改造方案默认采用：**admin=平台超管保持**；另选汇银内部账号做组织管理员；tzbank **默认不可** `org_skill:publish`（若产品坚持体验可发，则仅允许 publish 到台州组织且不可 `public`）。

---

## 3. 改还是不改？

**建议改**，且分阶段：

1. **不冲突、应立刻做的**：`public` 降级规则、历史技能补 `org_id`、roster 补组织成员声明、统一 tzbank 口径、中文权限映射（展示层）。
2. **必须重构但可增量的**：把组织管理员接到 `member_role` + authz 作用域；收敛 `bee.operator`。
3. **明确后置的**：组织知识库、组织配额、总行/分行层级（文档已说当前无层级）。

**不建议**的做法：

- 把现有 `admin` 直接改成「汇银组织管理员」再另造超管账号却不改 `require_admin` 全站门闩——会锁死控制面。
- 仅靠加一个 RBAC 角色名叫「超级管理员」而不动 `hub_users.role` / membership。
- 在 aibank / huiyin_fe 权限模板体系上「复刻」——Hub 是 QwenPaw 本地 SQLite 控制面，两套模型不要混用。

---

## 4. 目标架构（改造后）

```
① 平台身份（hub_users.role）
   admin ──► 超管 break-glass（无业务组织）
   user  ──► 进入 ②③

② 组织成员（hub_org_members）          ③ 能力角色（hub_rbac_*）
   org_id + member_role                  bee.member / 客户角色 / bee.org_admin
   member | admin（本组织）               决定动作资格（能否 publish/manage/…）
        \_______________________________/
                         │
                         ▼
④ 资源作用域
   · 组织技能：visibility + org_id + owner
   · 平台官方技能：skill:use（可选 org 授权表）
   ·（后置）组织 KB / 组织配额
```

技能可见性语义建议固化为：

| 值 | 含义 | 谁可设置 |
|---|---|---|
| `personal` | 仅本人 + 超管 | 成员 / 组织管理员 |
| `org` | 本组织成员 + 超管 | 成员 / 组织管理员 |
| `public`（或改名 `platform`） | 全平台登录用户 | **仅超管**；非超管写入一律改写为 `org` |

---

## 5. 分阶段改动方案

### P0 — 规则收紧与数据对齐（约 1～2 天，低风险）

**目标**：客户隔离不再依赖「大家自觉不选全员可见」；运维源与文档一致。

| # | 改动 | 主要位置 |
|---|---|---|
| P0.1 | 非超管 publish/update/share：`visibility=public` / `make_public` **强制改为 `org`**，API 返回明确提示 | `org_skills/routes.py`、`service.py` |
| P0.2 | 扫描并回填历史 `visibility=org` 且 `org_id=""` 的技能（绑到发布者主组织或下架） | 一次性脚本 + 审计 |
| P0.3 | roster 增加 `organizations` / `members`（或并行 yaml），`apply_user_sync_roster.py` ensure 成员关系；**仍不自动改 hub_role** | `local/hub_rbac/`、`apply_user_sync_roster.py` |
| P0.4 | 统一 tzbank：去掉 `org_skill:publish`（推荐）或保留但禁止 public；同步文档第十章表述 | `user_sync_roster.yaml` + 说明文档 |
| P0.5 | 控制台文案：「全员可见」对非超管显示为「组织内可见」或隐藏选项 | Console 技能发布/分享 UI |
| P0.6 | 权限名 / 技能名中文映射表（展示用，不改 permission string） | `catalog` 旁 metadata 或 Console i18n |

**验收**：

- 汇银成员看不到台州组织技能；台州看不到汇银。
- 非超管无法留下 `visibility=public` 的货架行。
- `manage.sh sync-users` 后组织成员关系可复现。

### P1 — 组织管理员真正生效（约 3～5 天，核心重构）

**目标**：三级管理员里的「组织级」可工作，且不越权。

| # | 改动 | 说明 |
|---|---|---|
| P1.1 | `AuthzContext` 增加组织作用域字段 | 从 `list_user_orgs` 解析 `admin_org_ids` |
| P1.2 | manage / 改可见性 / 精选 / 删除：校验资源 `org_id` | 超管跳过；无 `org_id` 的历史行仅超管或 owner |
| P1.3 | 新增系统角色模板 `bee.org_admin`（或收窄 `bee.operator`） | 含本组织语义下的 publish/manage、kb manage；**默认不含** 全局 `rbac:manage` |
| P1.4 | 开放「本组织」治理 API 子集 | 例如：查看本组织成员、调整本组织成员角色（不可提自己为超管）、管理本组织技能运营；仍禁止组织 CRUD / 全局 RBAC 模板 |
| P1.5 | `console_profile`：组织管理员 → `operator` 模式 + 本组织治理入口；`hub_governance` 全局项仅超管 | 避免再把 `rbac:manage` 当组织管理开关 |
| P1.6 | 指定汇银组织管理员账号（**不是**改现有 `admin`） | roster + org membership `member_role=admin` |
| P1.7 | 台州组织管理员（文档「待建设」） | 新建角色绑定或把 tzbank 提为台州 `member_role=admin`（若只需体验浏览则保持 member） |

**验收**：

- 汇银组织管理员可管理汇银 23 条组织技能，**不能**看到/改台州货架。
- 超管仍可 `include_all_org_scopes`。
- 无 Hub admin 时，组织管理员进不了用户全局禁用 / 系统级控制面。

### P2 — 平台官方技能与「组织官方技能」产品化（约 3～5 天）

**目标**：文档 7.3 的三类技能分发可说清、可执行。

| # | 改动 | 说明 |
|---|---|---|
| P2.1 | 约定：文件系统 `official_skills` = 平台官方；`hub_org_skills` 中组织管理员精选/标记 = 组织官方 | 可加字段 `listing_kind=personal\|org_official\|platform` 或用 `featured`+权限表达 |
| P2.2 | 成员发布：仅 `personal` / `org`；组织管理员可把本组织个人技能「提升」为组织官方 | 提升动作需 manage + 本组织 |
| P2.3 | （可选）`hub_org_official_skill_grants(org_id, skill_name)` | 平台官方 skill 按组织授权；取代部分「超大 custom 角色」 |
| P2.4 | 评估收窄默认 `bee.member`：去掉 `skill:use:*`，改为「基础包 + 组织授权包」 | **破坏性**；需迁移现有内部用户 roster |

**验收**：

- 仅超管能创建/维持 `public|platform` 货架项。
- 某官方 skill 可只对台州组织成员 `skill:use` 生效（若做了 2.3）。

### P3 — 知识库组织共享 + 配额归属（后置，单独设计）

| # | 改动 | 说明 |
|---|---|---|
| P3.1 | KB 记录增加 `org_id`；列表按组织过滤 | 与 customer_key 并存或迁移 |
| P3.2 | 权限：`org_kb:*` 判定叠加组织成员 | manage 限本组织 |
| P3.3 | 配额 defaults 支持 `org_id`；组织管理员可调本组织默认值；`quota:bypass` 仅超管或显式授权 | 中英文权限名一并定稿 |
| P3.4 | 客户侧隐藏工作区 / 知识库开关等无关项 | 走 `console_profile.features` + 客户角色 |

**验收**：独立测试手册；不回归 P0/P1 技能隔离。

---

## 6. 数据与迁移注意

1. **不要改 `admin` 的 hub_role**；另建汇银组织管理员用户或提升现有内部账号的 `member_role`。
2. **历史 `public` 技能**：P0 上线前导出清单；非超管发布的改为 `org` 并补 `org_id`。
3. **custom.\* 角色**：迭代期 roster 会覆盖同名非系统角色；组织管理员不要依赖 Console 临时勾选。
4. **安装态仍是个人的**：改造可见性不要误改成「组织安装一次全员生效」。
5. **测试**：扩写 `tests/unit/hub/test_authz_policy.py`；补组织作用域用例（同组织 manage 通过 / 跨组织拒绝 / 非超管 public 降级）。

---

## 7. 建议落地顺序（执行清单）

```text
[澄清] tzbank 是否允许 org_skill:publish；汇银组织管理员用哪个账号
   │
   ▼
[P0] public 强制降级 + 历史 org_id 回填 + roster 组织成员 + 中文映射
   │
   ▼
[P1] Authz 作用域 + bee.org_admin + 本组织治理 API/菜单 + 指定两边组织管理员
   │
   ▼
[P2] 组织官方技能提升流 +（可选）官方 skill 按组织授权 + 评估收窄 bee.member
   │
   ▼
[P3] 组织 KB + 组织配额（单独方案评审）
```

---

## 8. 工作量与风险摘要

| 阶段 | 风险 | 主要收益 |
|---|---|---|
| P0 | 低；可能打断依赖「伪全员可见」的演示技能 | 客户隔离闭环、运维可复现 |
| P1 | 中；API 权限面变化，Console 治理入口要拆 | 三级管理员可运营，不再靠超管代劳 |
| P2 | 中；收窄 `bee.member` 时内部用户需迁 roster | 平台/组织/个人三类技能叙事一致 |
| P3 | 中高；KB schema 变更 | 组织共享知识库与额度治理 |

---

## 9. 与现有文档的关系

- 现行技术说明：[`hub-permission-model.md`](./hub-permission-model.md)（能力 + 所有权 + 安装态）——**保留**，本方案在其上增加「平台身份 + 组织作用域」。
- 控制台改造：[`Hub控制台与技能市场改造方案.md`](./Hub控制台与技能市场改造方案.md) — P1 的 nav/治理拆分应与之对齐。
- 用户业务说明：仓库根目录《小蜜蜂Hub权限与用户结构说明_已更新.docx》— 建议在 P0 后回写「已落地 / 待建设」状态，去掉 admin=汇银组织管理员的歧义表述。

---

## 10. 待产品拍板（阻塞实现的问题）

1. **tzbank**：能否向台州组织发布技能，还是纯消费者？
2. **汇银组织管理员**：具体账号是谁？（不可用现网 `admin` 冒充）
3. **`public` 字段**：保留名称但仅超管可写，还是 rename 为 `platform`？
4. **默认成员是否继续 `skill:use:*`**：内部便利 vs 多租户最小权限，是否在 P2 收窄？
5. **组织管理员能否邀请/移除本组织成员**：P1 做不管，决定 API 范围。

拍板后可直接按 P0 → P1 开工；P3 单独立项。
