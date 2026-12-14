# 平台官方技能 · 组织授权（skill_org_grants）

> 与用户 RBAC（`skill:use`）正交的**组织分发轴**。实现：`qwenpaw.hub.skill_grants`。

## 模型

| 轴 | 决定什么 | 存哪儿 |
|---|---|---|
| **能力（RBAC）** | 这个用户能不能用某官方技能 | `hub_rbac_*` / `skill:use:<name>` |
| **组织授权（本模块）** | 这个官方技能分发给哪些业务组织 | `hub_skill_org_grants` |

两条轴**都要通过**才进入 `allowed_skills`，并被 `sync_official_skills` 刷进 runtime。

## 合同语义

对每个官方 `skill_key`（与 `OFFICIAL_SKILLS` / 包目录名一致）：

- **表中无任何行** → **全平台**：所有组织成员只要 RBAC 允许即可获得。
- **有 ≥1 行** → **按组织**：仅 `org_id` 命中的成员（及 Hub 超管）可获得。
- 把某 skill 的授权列表设为空数组 → 删除全部行，回到全平台。

Hub `admin` 旁路组织过滤（仍可全量同步）。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/hub/admin/skill-org-grants` | 目录视图：每个官方技能 + 当前 org_ids / scope |
| GET | `/api/hub/admin/skill-org-grants?skill_key=` / `?org_id=` | 原始 grant 行 |
| PUT | `/api/hub/admin/skill-org-grants` | body: `{ skill_key, org_ids }` 整表替换该技能授权 |

需 Hub 超管 + `rbac:manage`（超管自带）。

## 声明式运维（roster）

`local/hub_rbac/user_sync_roster.yaml`：

```yaml
skill_org_grants:
  shuju-chuli: [huiyin]
  quanshang-xinxi-fenlei: [huiyin]
  yuqing-baogao: [huiyin]
```

`manage.sh sync-users` / `apply_user_sync_roster.py` 幂等写入。Console 里改完也应回写 roster，避免下次同步冲掉。

## Console

Hub 治理 → 访问控制 → **官方技能授权** 页签。

## 与货架技能的关系

官方包与组织货架技能是**同一类 skill 元素**语义（名称、启用、安装态），差异在：

- 发布者 / 来源（平台官方目录 vs 用户发布货架）
- 可见性（本模块组织授权 vs `visibility=personal|org|platform`）
- 能力字符串（`skill:use:<name>` vs `org_skill:*`）

本表只管**平台官方目录**的组织分发，不改货架行。
