# BeeAgent Hub RBAC 扩展（方案 B）

在 QwenPaw Hub 上叠加业界常见的 **RBAC + 配额**，不替换原有 `admin`/`user` 布尔角色。

多租户组织轴（汇银 / 台州等）与 RBAC 双轴独立：组织挂靠用 `hub_org_members`，能力用角色权限。详见 [`../docs/Hub多租户权限改造方案.md`](../docs/Hub多租户权限改造方案.md) 与 [`../docs/hub-permission-labels-zh.md`](../docs/hub-permission-labels-zh.md)。

## 迭代期：按用户重建同步

声明式清单：[`user_sync_roster.yaml`](./user_sync_roster.yaml)

| 命令 | 作用 |
|------|------|
| `./local/scripts/manage.sh sync-users` | 按 roster 重申各用户角色 + 期望的组织技能安装 |
| `./local/scripts/manage.sh sync-users --dry-run` | 只打印将要做的变更 |
| `./local/scripts/manage.sh sync-skills --force` | **先** `sync-users`，再刷全部 runtime 官方 Skills/工具 ACL |
| `./local/scripts/manage.sh restart` | 重启 Hub 后自动走 `sync-skills`（含 roster） |

当前账号与期望（详见 yaml）：

| 用户 | 组织角色 | RBAC | 同步刷新要点 |
|------|----------|------|----------------|
| `admin` | （无组织） | Hub 超管旁路 | 全量 Skills/工具；运营与审计自测 |
| `lutianhao` | 汇银 member | `bee.member` | 主测：市场发布/安装/分享/沙箱 |
| `tianmeng` | 汇银 member | `bee.member` | 遂宁日报技能 owner |
| `dengshan` | **汇银 admin** | `bee.member` | 组织管理员：成员 / RBAC / 配额 |
| `wangtao` | **汇银 admin** | `bee.member` | 组织管理员；装 `demo-org-skill` |
| `chenyanan` | 汇银 member | `bee.member` | 标准成员 |
| `fengdailin` / `liunian` / `yuying` / `shangbin` | 汇银 member | `bee.member` | 标准成员 |
| `xujin` | 汇银 member | `bee.member` | 已停用；roster 保底 |
| `tzbank-admin` | **台州 admin** | `bee.member` | 台州组织管理员：成员 / RBAC / 配额 |
| `tzbank` | 台州 member | `bank_taizhou` | 客户体验；无 KB/工作区入口（`nav.hide`） |

改权限或加新用户：

1. 编辑 `user_sync_roster.yaml`
2. `./local/scripts/manage.sh sync-skills --force`
3. 让在线用户刷新页面 / 必要时重启其个人 runtime

查看现状对照：

```bash
python3 local/scripts/apply_user_sync_roster.py --dump
```

## 权限字符串

```
chat:use
skill:use                 # 任意官方 skill
skill:use:<skill_name>
tool:use / tool:use:<name>
org_skill:publish         # 发布/更新自己的组织技能
org_skill:manage          # 运营货架（精选/代管）；需组织作用域
org_kb:use|write|manage
rbac:manage
quota:bypass
```

## 内置角色

| role_id | 含义 |
|---------|------|
| `bee.member` | 默认可聊天 + 全部官方 Skill + 联网工具 + 组织技能发布 + KB 读写 |
| `bee.restricted` | 仅 `chat:use` |
| `bee.operator` | **已弃用**；请用组织 `member_role=admin` |
| `custom.<user_id>` | 成员页勾选偏离模板时自动生成 |

Hub 原生 `role=admin` **不依赖**上表，直接旁路全部检查，且不挂靠业务组织。

## 配额

解析顺序：用户覆盖 → **业务组织默认**（`beeagent_rbac_org_quota:<org_id>`）→ Hub 全局默认（`beeagent_rbac_defaults`）。

- 超管：Hub 治理 → 组织默认
- 组织管理员：`GET/PUT /api/hub/orgs/{org_id}/quota-defaults`（本组织治理 → 配额）

## 回滚

`HUB_ORG_SCOPED_ADMIN=0`：关闭组织作用域 manage 校验（回到全局 `org_skill:manage`）。默认开启。

## 管理 UI

- Hub 超管：用户 / 全局 RBAC / 组织 / 官方技能授权 / 审计
- 组织管理员：侧栏「本组织治理」→ 成员 + 能力角色 + 配额；技能运营走技能市场

## API 摘要

- `GET /api/hub/me/entitlements` / `GET /api/hub/me/console-profile`
- `GET/PUT /api/hub/admin/rbac/*`（超管）
- `GET/PUT /api/hub/orgs/{org_id}/members*`、`.../rbac/*`、`.../quota-defaults`
- `GET/PUT /api/hub/admin/skill-org-grants`
