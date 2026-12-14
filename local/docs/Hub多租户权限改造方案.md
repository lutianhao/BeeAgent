# Hub 多租户权限改造方案

> 对照文档：`小蜜蜂Hub权限与用户结构说明_已更新.docx`（2026-12-08）  
> 对照现状：QwenPaw Hub RBAC / 组织 / 技能市场（见 `hub-permission-model.md`）  
> 结论：**可以改，没有架构级死结**；但若按文档第七章「目标形态」原样落地，会撞上若干真实卡点，需要分阶段、先补边界再扩能力。

---

## 1. 一句话结论

**2026-12-10 起已落地**「**平台超管 / 组织管理员 / 成员**」三级体系：管理权按组织作用域生效，`public`→`platform` 仅超管可写，官方技能可按组织授权，本组织治理（成员 / RBAC / 配额）与客户侧导航裁剪可用。

下文 §2～§3 保留改造前对照备查；以 §10 实施进度为准。

---

## 2. 现状 vs 目标对照（改造后）

| 维度 | 文档目标 | 当前实现 | 状态 |
|---|---|---|---|
| 账号身份 | 超级管理员 / 普通用户 | `hub_users.role=admin` 为平台超管（不挂组织） | 已对齐 |
| 能力角色 | 成员 / 组织管理员 / 客户定制 | `bee.member` + `member_role=admin` + `custom_roles`；`bee.operator` 已弃用 | 已对齐 |
| 组织归属 | 并列业务组织，双轴独立 | roster schema v2 声明 orgs + member_role | 已对齐 |
| 技能可见性 | 个人 / 组织 / 全平台（仅超管） | `personal` / `org` / `platform`；非超管写路径降级 | 已对齐 |
| 平台官方技能 | 超管发布；可按组织授权 | `hub_skill_org_grants` + entitlements 过滤 | 已对齐 |
| 组织官方技能 | 组织管理员标记、本组织可见 | `listing_kind=org_official` | 已对齐 |
| 知识库 | 个人 / 组织共享 | `personal` / `org` / `platform` + 业务 `org_id` | 已对齐（种子库仍为共享空 org_id） |
| 配额 | 组织管理员调本组织 | `/api/hub/orgs/{org_id}/quota-defaults` | 已对齐 |
| 菜单 | 成员 / 运营 / 管理 | `console_profile`；客户无 KB/tool 通配时藏工作区等 | 已对齐 |
| 运维清单 | 组织 + 角色一起配 | `user_sync_roster.yaml` schema 2 | 已对齐 |
| 台州组织管理员账号 | 待建设 → 已建 | `tzbank-admin`（`taizhou-bank` / `member_role=admin`）；`tzbank` 仍为客户体验 member | 已对齐 |

---

## 3. 冲突点与卡点

### 3.1 硬冲突（不改会违背目标）

1. **组织管理员未接入鉴权**  
   `hub_org_members.member_role=admin` 仅存储/展示；`AuthzContext`、`org_skill_allowed`、管理 API、`console_profile` 都不读它。文档里的「组织管理员」今天不等于任何可执行权限。

2. **`org_skill:manage` / `bee.operator` 是 Hub 全局能力**  
   持有者可管理**任意**货架项（不限本组织），但跨组织**列表总览**又仅 Hub admin。结果是：要么权限过大（改别人家技能），要么 UI 上看不到别家却仍可能通过 ID 操作——边界语义与「并列组织管理员」不一致。

3. **`visibility=public`（全平台可见）未锁死超管**  
   发布 / 改可见性 / `share.make_public` 路径允许非 admin 设为 `public`。文档要求：普通用户与组织管理员选「全员可见」**强制降为组织内可见**。

4. **治理 API 仍绑死 Hub admin**  
   `/api/hub/admin/organizations*`、`/admin/rbac*` 走 `require_admin`。即便给用户 `rbac:manage` / 组织 admin，也进不了「管本组织成员 / 本组织角色」的真实入口（Console 治理区同样偏 Hub admin）。

### 3.2 中等卡点（可分期，但要设计清楚）

5. **默认成员过宽**  
   `bee.member` = `skill:use:*` + `tool:use:*` + `org_skill:publish` + KB 写。与文档「客户逐项放开、内部再给成员」一致于内部场景，但**新用户默认**过宽，不利于多租户客户组织。

6. **官方技能通道 ≠ 组织货架**  
   平台官方技能走 runtime 同步 + `skill:use`；组织技能走 `hub_org_skills`。文档「平台官方技能按目标组织授权」若要做细，需在官方通道加 **org allowlist**，或把「面向客户的平台技能」迁到货架 `public/platform` + 授权表。两套并存时产品语义易混。

7. **知识库无业务组织维度**  
   现有 KB 更像 Hub 租户级 + `customer_key`，不是「汇银 / 台州」并列隔离。组织共享 KB 不能只改权限名，要动数据模型。

8. **配额是 Hub 级，不是组织级**  
   `DEFAULT_ORG_QUOTA` / `beeagent_rbac_defaults` 名含 org，实为整站默认。组织管理员「管本组织配额」目前无挂点。

9. **roster 不同步组织轴**  
   `user_sync_roster.yaml` 可重申 RBAC，但组织成员关系靠 Console/SQL。重启同步后容易出现「角色对了、组织挂错/丢失」的运维风险。

10. **文档用语与代码角色名不完全对齐**  
    文档：超级管理员、组织管理员、成员、台州定制角色。  
    代码：`hub_users.admin`、`bee.operator`、`bee.member`、`bank_taizhou`、`member_role=admin`。  
    若不做映射表，产品和研发会对「当前 admin 算不算汇银组织管理员」持续打架（文档第十一章也写了这种过渡叙事）。

### 3.3 非冲突 / 可复用资产

- 三层门禁思路（身份 → 能力 → 资源可见）与现有 Capability / Ownership / Install 可叠加，不必废弃。
- 组织技能列表已按 `viewer_org_ids` 过滤；跨组织总览仅 Hub admin——与文档一致。
- 角色与组织双轴独立——模型已支持，缺的是「组织角色」生效与运维声明。
- 定制角色（如 `bank_taizhou`）、权限字符串、审计、`console_profile` 三模式均可延续。
- aibank / huiyin_fe 权限模板是另一套产品栈，**不必并入本次 Hub 改造**（避免范围爆炸）。

---

## 4. 推荐目标模型（在现有结构上演进）

保持两套身份语义，但职责拆清：

```
① Hub 身份（平台）     hub_users.role = admin | user
② 组织身份（租户内）   hub_org_members.member_role = member | admin
③ 能力角色（动作资格） hub_rbac_* （bee.member / 定制角色 / 可选弃用全局 bee.operator）
④ 资源范围             org_id + visibility(+ 未来 platform) + ownership + install
```

**规则建议：**

| 身份 | 能力来源 | 资源范围 |
|---|---|---|
| Hub `admin` | 旁路 `*` | 全部组织、全部货架、平台官方发布、系统配置 |
| 组织 `member_role=admin` | 等价本组织运营权（见下） | **仅**所属 `org_id` |
| 普通成员 | RBAC 角色（默认收紧或 `bee.member`） | 本组织可见资源 + 本人 ownership |
| 客户账号 | 定制 RBAC（如 `bank_taizhou`） | 本组织 + 逐项 skill/tool |

**组织管理员最小权限包（建议新语义，而非复用裸 `org_skill:manage`）：**

- 本组织：成员查看/邀请/移除（不可改 Hub admin、不可跨组织）
- 本组织：组织技能 manage / 设「组织官方」
- 本组织：知识库 manage（待 KB 有 `org_id` 后）
- 本组织：配额查看/调整（待配额按 org 后）
- **不可**：设 `visibility=platform/public`、改系统角色目录、看其他组织货架总览

**可见性枚举建议：**

| 值 | 含义 | 谁可发布 |
|---|---|---|
| `personal` | 仅本人 + Hub admin | 成员 / 组织管理员 |
| `org` | 本组织成员 + Hub admin | 成员 / 组织管理员 |
| `platform`（或沿用 `public` 但改语义） | 全平台登录用户 | **仅 Hub admin** |

非超管选择全平台 → **服务端强制降为 `org`**（写路径统一拦截，前端仅做提示）。

---

## 5. 分阶段改动方案

### Phase 0 — 边界收紧（低风险、对齐文档已强调规则）

**目标：** 先堵住「全员可见被滥用」和「全局 manage 语义不清」，不引入新角色体系。

| 项 | 改动 | 主要位置 |
|---|---|---|
| P0-1 | 非 Hub admin 设置 `visibility=public` / `make_public` → 拒绝或强制降为 `org` | `org_skills/routes.py`、`service.py` |
| P0-2 | 存量 `public` 且非超管发布的条目：审计清单 + 可选批量降为 `org` | 一次性脚本 / 运维 SQL |
| P0-3 | `org_skill:manage` 增加 **caller 所属 org 与 skill.org_id 交集** 校验（无交集则拒绝） | `authz/policy.py` + routes |
| P0-4 | 文档/中文映射：权限名、角色名对照表（产品用语 ↔ 代码 id） | `local/docs` + Console 文案 |
| P0-5 | roster 增加 `organizations` / 每用户 `org_ids` + `member_role`，apply 脚本可幂等写入 | `user_sync_roster.yaml`、`apply_user_sync_roster.py` |

**验收：** tzbank / 汇银成员无法把技能变成全平台可见；持 `manage` 但不能跨组织改货架；同步可重建组织挂靠。

### Phase 1 — 组织管理员真正生效（核心）

**目标：** 把文档「三级管理员」落到可执行鉴权，而不再依赖「把某人设成 Hub admin」或「塞全局 bee.operator」。

| 项 | 改动 |
|---|---|
| P1-1 | `AuthzContext` 增加 `org_ids`、`admin_org_ids`（从 `hub_org_members` 解析） |
| P1-2 | 定义 `is_org_admin_for(org_id)`；组织技能 manage / 下架他人技能必须 `org_id ∈ admin_org_ids` 或 Hub admin |
| P1-3 | 开放「组织范围」管理 API（或给现有 admin API 增加 org-scoped 变体）：本组织成员 CRUD；禁止操作非本组织 |
| P1-4 | Console：组织管理员进入「本组织治理」子集（成员、本组织技能运营）；完整 Hub 治理仍仅超管 |
| P1-5 | `console_profile`：`nav.mode=operator` 由「本组织 admin 或本组织 manage」驱动，而不是全局 `org_skill:manage` |
| P1-6 | 逐步弃用「无组织作用域的 bee.operator」：迁移为「某组织 member_role=admin」+ 可选保留平台级运营角色（慎用） |
| P1-7 | 澄清产品叙事：当前 `admin` 账号 = **平台超级管理员**（无业务组织）；汇银组织管理员另指定内部账号 |

**验收：**

- 汇银组织管理员可管汇银技能与成员，看不到/改不了台州。
- 台州组织管理员（待建设账号）同理。
- Hub `admin` 仍可全局管控且可不挂靠组织。

### Phase 2 — 技能分发模型对齐

| 项 | 改动 |
|---|---|
| P2-1 | 货架增加 `listing_kind` 或约定：`personal` / `org_official` / `platform_official`（也可用 visibility + flag） |
| P2-2 | 仅组织管理员或 Hub admin 可标记/发布「组织官方技能」；成员默认可发个人/组织可见，不可标官方 |
| P2-3 | 平台官方：继续走 `official_skills` **或** 货架 `platform`；若需「只对某组织可见的平台技能」，加 `hub_skill_org_grants(org_id, skill_key)` |
| P2-4 | 技能市场列表：成员只见本组织 `org` + 已授权 platform + 自己的 personal；超管可切换组织视角 |
| P2-5 | 历史无 `org_id` 的 org 可见技能：绑定到正确组织或保持「仅作者/超管」 |

**验收：** 市场可见性与文档第六、七章一致；「能调用」仍由 RBAC `skill:use` / 安装态决定（可见性 ≠ 授权，保持现有原则）。

### Phase 3 — 知识库 / 配额 / 体验收尾（文档待建设项）

| 项 | 改动 |
|---|---|
| P3-1 | KB 表增加业务 `org_id`；`org_kb:*` 校验组织成员；组织共享与个人库分离 |
| P3-2 | 配额按 `org_id` 默认值 + 用户覆盖；组织管理员可调本组织（无 `quota:bypass` 全局旁路除非超管） |
| P3-3 | 客户侧 Console：按 entitlements 隐藏工作区/知识库等无关入口（扩展 `nav.hide` / features） |
| P3-4 | 权限名、技能名完整中文映射（治理 UI + 客户可见文案） |

---

## 6. 建议实施顺序与依赖

```mermaid
flowchart LR
  P0[P0 边界收紧] --> P1[P1 组织管理员生效]
  P1 --> P2[P2 技能分发对齐]
  P1 --> P3[P3 KB/配额/体验]
  P2 --> P3
```

- **可立刻做：** P0（尤其 public 降级 + manage 按 org 校验 + roster 带组织）。
- **主路径：** P1（没有它，第七章三级管理员只是文案）。
- **P2 / P3：** 可并行设计，但建议 P1 合并后再上「组织官方」与 KB，避免权限主体再次返工。

---

## 7. 数据与兼容策略

1. **不改** `hub_users.role=admin` 的 break-glass 语义；避免再引入第二个「伪超管」。
2. **启用** 已有 `member_role=admin`，避免再发明平行字段；若需多组织任职，保持「每行一个 org 的角色」。
3. **`public` 兼容：** 短期继续存 `public`，语义改为「仅超管可写」；或迁移列值为 `platform`（需迁移脚本 + 前后端枚举同步）。
4. **`bee.operator`：** 存量若无人使用可标记 deprecated；若有人使用，迁移脚本改为对应组织的 `member_role=admin` 并剥离全局 manage。
5. **roster：** `schema_version` 升到 2；增加 orgs 声明；apply 时先 ensure orgs → members → roles。
6. **测试：** 扩展 `tests/unit/hub/test_authz_policy.py`；补「跨组织拒绝」「public 降级」「组织管理员可管本组织」用例。

---

## 8. 风险与回滚

| 风险 | 缓解 |
|---|---|
| 收紧 `public` / manage 后，现有运营账号突然不能改技能 | 上线前用 roster/审计列出 `bee.operator`、`org_skill:manage`、public 技能；先指定汇银组织管理员 |
| 组织管理员 API 放开过猛导致越权 | 所有写接口强制 `org_id` 作用域；禁止自提权为 Hub admin |
| 官方技能双通道让客户困惑 | 产品文案区分「平台技能」与「组织技能市场」；授权表未上线前不承诺「按组织裁剪平台技能」 |
| KB/配额未就绪就承诺组织管理员能管 | Phase 1 明确：组织管理员 v1 只管成员 + 组织技能；KB/配额进 Phase 3 |
| Console 热更新/无 build 环境 | 治理 UI 改动需按现有前端发布方式；权限关键逻辑以后端强制为准 |

回滚：P0/P1 以 feature flag（如 `HUB_ORG_SCOPED_ADMIN=1`）开关组织作用域校验；关旗后回到「仅 Hub admin + 全局 RBAC」行为。

---

## 9. 工作量粗估（供排期）

| 阶段 | 后端 | 前端 | 运维/数据 | 合计量级 |
|---|---|---|---|---|
| P0 | 小 | 小（文案/提示） | 中（roster/存量扫描） | 数人日 |
| P1 | 中大 | 中（本组织治理） | 小 | 1～2 周 |
| P2 | 中 | 中（市场/发布流） | 中（历史技能打标） | 1～2 周 |
| P3 | 大 | 中 | 中 | 视 KB 范围，单独立项 |

---

## 10. 已拍板决策（2026-12-10）

| # | 议题 | 决策 |
|---|---|---|
| 1 | `admin` 身份 | **固定为平台超管**，不加入任何业务组织 |
| 2 | 汇银组织管理员 | **从内部成员中指定**；`admin` 只做平台超管，不挂靠汇银/台州 |
| 3 | 全平台可见字段 | **`public` 改名为 `platform`**（含迁移与前后端枚举） |
| 4 | 成员发组织可见技能 | **允许**成员发布 `visibility=org` 的技能 |
| 5 | 平台官方技能 | **按组织授权一并设计**；官方技能与他人发布的技能视为**同一类 skill 元素**，差异只在权限、发布者、可见范围/授权，不另起异构模型 |
| 6 | 组织管理员改本组织 RBAC | **允许**组织管理员自主管理本组织成员的角色/权限（不得提权为 Hub 超管、不得跨组织） |

### 对方案的直接影响

- **P1** 需包含：本组织 RBAC 管理 API + Console（作用域锁死 `admin_org_ids`）。
- **P2** 提升优先级：统一 skill 资源模型 + `hub_skill_org_grants`（或等价授权表），官方包与货架技能对齐为同一元素语义。
- **可见性迁移**：存量 `public` → `platform`，非超管写路径禁止/降级为 `org`。

### 改造前备份

- 周期备份：已有 crontab 每天 **02:30** `manage.sh backup`（滚动包）；改造窗口已将 `BACKUP_RETAIN_DAYS` 从 3 调整为 **7**。
- 钉住备份（不进滚动清理）：`local/backups/hub/pinned/hub-pre-rbac-migration-20261210-012934.tar.gz`  
  清单与 CSV：`local/backups/hub/pinned/manifests/`  
  control.db 单文件快照同目录。

### 实施进度（2026-12-10）

| 项 | 状态 |
|---|---|
| P0 `public`→`platform` + 非超管降级/拒绝 | 已落地（后端 + Console；兼容读 `public`；FE 隐藏非超管 platform 选项） |
| P0 manage 按组织作用域 | 已落地（`AuthzContext.can_manage_org_skill`）；回滚 `HUB_ORG_SCOPED_ADMIN=0` |
| P0 中文权限映射 | 已落地：`hub-permission-labels-zh.md` + catalog API |
| P1 `org_ids` / `admin_org_ids` 进 entitlements | 已落地 |
| P1 组织管理员成员 API | 已落地：`/api/hub/orgs/{org_id}/members*` |
| P1 组织管理员本组织 RBAC | 已落地：`/api/hub/orgs/{org_id}/rbac/*` |
| P1 console_profile 组织运营模式 | 已落地（`org_governance` / operator） |
| P1 `bee.operator` 弃用 | 已标记 deprecated；组织管理员不可分配 |
| P2 `hub_skill_org_grants` 规范模块 | 已落地 |
| P2 `listing_kind` / 组织官方 | 已落地：`personal\|org\|org_official\|platform_official` |
| P2 市场可见性对齐授权 | 已落地：platform 货架行尊重 skill_org_grants |
| roster 声明组织挂靠 / 官方技能授权 | 已落地（schema_version=2；含 fengdailin/liunian/yuying/shangbin/xujin） |
| 汇银组织管理员 | **dengshan、wangtao**（`member_role=admin`） |
| Console 本组织治理 | 成员 + 能力角色 + 配额 + 技能运营入口 |
| P3 KB `org_id` | 已落地；列表按组织过滤；`public`→`platform` |
| P3 配额按组织 | 已落地：`/api/hub/orgs/{org_id}/quota-defaults` |
| P3 客户侧 `nav.hide` | 已落地：无 `org_kb:use` 隐藏知识库；受限客户再藏工作区/文件等 |
| P3 KB 个人 / 组织共享 | 已落地：`visibility=personal\|org\|platform` + 创建 UI |
| 系统种子 KB | 平台共享模板（`visibility=platform`、空 `org_id`） |
| 历史空 `org_id` 技能 | `demo-org-skill` 已绑 `huiyin`；无空 org 组织可见技能 |
| roster ensure-install | 安装时传入 `viewer_org_ids`，不再误拒同组织成员 |
| 台州组织管理员账号 | **tzbank-admin** 已创建（`taizhou-bank` admin）；初始密码 `local/secrets/tzbank-admin.txt` |

---

## 11. 总结

- **客户权限框架（三级身份 + 组织作用域 + 技能可见性/官方授权 + 本组织治理 + KB/配额）已落地**，见 §10 进度表。
- 平台超管不挂业务组织；汇银 org admin = dengshan/wangtao；台州 org admin = tzbank-admin；客户体验 = tzbank。
- 回滚：`HUB_ORG_SCOPED_ADMIN=0`；钉住备份见 §10「改造前备份」。
- 边角：系统种子知识库为平台共享模板（`visibility=platform`、空 `org_id`）；组织自建库带业务 `org_id`；个人库用 `visibility=personal`。

相关实现入口：`qwenpaw.hub.authz`、`qwenpaw.hub.rbac`、`hub/org_skills/*`、`hub/organizations/*`、`hub/org_kb/*`、`local/hub_rbac/user_sync_roster.yaml`。
