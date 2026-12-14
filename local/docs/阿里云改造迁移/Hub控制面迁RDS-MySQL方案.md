# Hub 控制面迁云 SQL（RDS MySQL）方案说明

> 背景：希望把用户信息、租户、Runtime 元数据、组织技能/知识库索引、RBAC、审计等**控制面状态**放到阿里云 RDS MySQL，提升稳定性与安全性。  
> 关联选型：[Agent 服务接入方案](./Agent服务方案(1).html)（远端沙箱 FC / AgentBay）、[RDS MySQL](https://www.aliyun.com/product/rds-for-mysql)、[函数计算 FC](https://www.aliyun.com/product/fc)。  
> 竞对与分层落库：[竞对存储调研与BeeAgent落库对照.md](./竞对存储调研与BeeAgent落库对照.md)  
> 日期：2026-11-28

---

## 1. 问题是什么

### 1.1 现状

BeeAgent Hub 的核心控制面数据在宿主机单文件：

```text
~/.qwenpaw/hub/control.db          # SQLite（用户 / Runtime / 组织技能 / KB / RBAC / 审计…）
~/.qwenpaw/hub/runtimes/*/         # 个人工作区文件（约 GB 级，非 SQL）
~/.qwenpaw/hub/org_skills/         # 技能包文件
~/.qwenpaw/hub/org_kb/             # 知识库原始文件
```

当前 `control.db` 体量约数百 KB～数 MB，但**所有 Hub 用户与配置性命交关**。本机已出现过 `control.db.malformed-*` 备份，说明「单机 SQLite + WAL」在异常断电/并发下确有损坏风险。

代码层：`qwenpaw.hub.database` / `org_skills` / `org_kb` / `rbac` 等大量直接 `import sqlite3`，并使用 SQLite 方言特性（`FTS5`、`json_valid`、`json_extract`、`PRAGMA`、`COLLATE NOCASE`、`INSERT OR IGNORE` 等）。**没有**现成的「可切换 Postgres/MySQL」仓储抽象。

### 1.2 目标（你想要的）

| 目标 | 说明 |
|------|------|
| 稳定 | 托管备份、主从/多 AZ、避免单文件损坏拖垮全站 |
| 安全 | VPC 内网、账号权限分离、审计、不把库暴露公网 |
| 范围 | **优先**：用户、租户、Runtime 元数据、凭证索引、RBAC、设置、审计、组织技能/KB **元数据** |
| 非目标（本期） | 用 SQL 替代个人 `/workspace` 文件；用 FC 替换个人 Runtime；上 AnalyticDB 做 OLAP |

### 1.3 和「Agent 服务方案」的关系

方案 HTML 强调：复用服务器，**沙箱用 FC**，任务状态可用现有库/可选 RDS，沙箱不直连 DB。

本文是另一条线：**把 BeeAgent Hub 自己的控制面从 SQLite 迁到 RDS MySQL**。  
两条线可并行：FC 管「危险代码执行」；RDS 管「谁是谁、装了什么、Runtime 在哪」。

---

## 2. 迁什么 / 不迁什么

### 2.1 应迁入 RDS（控制面）

| 表族（现 SQLite） | 内容 |
|-------------------|------|
| `hub_users` / `hub_tenants` | 账号、角色、资料 |
| `tenant_credentials` | 租户级凭证密文（仍加密；密钥管理另议） |
| `runtimes` | 个人 Runtime 元数据、状态、endpoint |
| `hub_settings` / `hub_schema` | 注册模式等全局配置 |
| `hub_rbac_*` | 角色、配额、用量 |
| `hub_org_skills` / `hub_org_skill_installs` | 组织技能元数据与安装关系 |
| `hub_org_kbs` / `hub_org_kb_docs` / `chunks` / grants / feedback | 组织知识库元数据与检索索引行 |
| `hub_audit_events` 等 | 审计、邀请、模型连接与预算等 |

### 2.2 会话 / 执行状态：要恢复，但不等于整包塞进 MySQL

当前对话恢复**不依赖** `control.db`，而依赖个人 Runtime 工作区里的 JSON：

```text
~/.qwenpaw/hub/runtimes/<personal-*>/working/workspaces/<agent>/sessions/
  console/<user>_<session>.json     # SafeJSONSession：消息、agent.state 等
```

单文件常见几十 KB～数百 KB（长对话可更大）。重启个人 Runtime / Hub 后，只要**该目录还在**，打开原会话即可从磁盘 `load_session_state` 恢复。  
「正在流式输出的那一次」在内存里；断线重连靠 Console 能力 + 进程仍在，**不是**靠 SQL。

| 状态类型 | 现在在哪 | 要不要进云 | 建议 |
|----------|----------|------------|------|
| 对话列表 / chat 元数据 | Runtime 侧 chats 管理（文件） | 建议**索引**进 RDS | `chat_id, user_id, session_id, updated_at, storage_uri` |
| 会话正文 + agent.state | `sessions/**/*.json` | **要持久化**，优先 **OSS/云盘**，不必整行塞 MySQL | 对象存储 + 原子覆盖；RDS 只存指针 |
| 进行中的流式 turn | 进程内存 | 一般不入库 | 进程保活 / 重连；异常则该 turn 失败可重试 |
| FC 异步任务（方案 HTML） | 尚无 | **要**进 RDS/现有库 | 任务 ID、状态、重试、结果索引（小行） |
| 记忆 / digest | workspace `memory` 等目录 | 后期再议 | 仍偏文件或专用记忆库 |

**结论：**  
- 「用户信息」→ RDS；  
- 「会话能不能恢复」→ 必须有**可靠的会话持久化**；  
- 实现上推荐 **RDS 存索引 + OSS（或托管盘）存会话 JSON**，而不是把整份 `agent.state` 当 MySQL 大 JSON 行高频写。  
若坚持「只要一个 RDS」：可用压缩 JSON 列做冷备/小规模，但长对话与每 turn 写库会贵、慢，需限流与归档。

### 2.3 继续留文件系统（对象存储可后续）

| 路径 | 原因 |
|------|------|
| `runtimes/*/working`（除已上云的会话对象外） | 技能副本、产物、本地工具工作区 |
| `runtimes/*/secrets` | 运行时密钥文件；可逐步收口到 KMS，但不是「整表迁 MySQL」 |
| `org_skills/` 包体、`org_kb/` 原文 | 大文件；元数据在库，二进制/Markdown 仍文件或改 OSS |

### 2.4 方言难点（必须改造）

| SQLite 特性 | MySQL 侧思路 |
|-------------|--------------|
| `FTS5`（组织 KB 检索） | `FULLTEXT` / 外部检索（OpenSearch）/ 先 LIKE 降级 |
| `json_valid` / `json_extract` | MySQL JSON 类型与 `JSON_EXTRACT` |
| `COLLATE NOCASE` 用户名 | `utf8mb4_ci` 或应用层统一 lower |
| `PRAGMA` / 单文件 WAL | 连接池 + InnoDB；**去掉** bwrap 内挂载 host `control.db` 的假设 |
| 个人 Runtime 经 `QWENPAW_HUB_CONTROL_DB` 读库 | 改为 **Hub API / 内网 SQL 代理**，禁止沙箱直连生产库（与 Agent 方案一致） |

---

## 3. 为什么「直接换连接串」不够

1. 全库 API 绑死 `sqlite3.Connection` 与 `?` 占位、`Row` 工厂。  
2. 组织 KB 依赖 FTS5；不改检索就无法完整迁移。  
3. 进程隔离层把 `control.db` **bind 进 bwrap**；迁云后个人 Runtime 不应再持有 DB 文件句柄。  
4. 无迁移/双写工具链；需停机或双写窗口。

因此这是一次 **中等偏大的工程**（估：**2～4 人周** 做到「控制面可切 RDS + 回滚」，视 FTS 与 Runtime 访问改造深度而定），不是配置项。

---

## 4. 推荐改动方案（分阶段）

### 阶段 0 — 决策与基线（0.5～1 天）

- 确认 RDS 地域与 Hub 同 VPC（或专线）；**不对公网开放**。  
- 规格：现数据量很小，可先最小规格 + 自动备份；预留连接数（Hub + 运维）。  
- 盘点：导出表清单、行数、是否含必须迁移的历史审计。  
- 明确：**本期不迁 workspace 文件**。

### 阶段 1 — 仓储抽象（关键路径，3～5 天）

在 `qwenpaw.hub` 增加统一数据访问层，例如：

```text
hub/store/
  backend.py          # Protocol：connect / transaction
  sqlite_backend.py   # 现有行为封装（默认）
  mysql_backend.py    # RDS
```

优先改写的模块（按依赖顺序）：

1. `database.py` 初始化与 `hub_users` / `hub_tenants` / `runtimes` / `tenant_credentials`  
2. `rbac/store.py`  
3. `org_skills/store.py`  
4. `org_kb/store.py`（FTS 可先降级或第二阶段）  
5. 审计 / 设置 / 模型预算等

配置示例（概念）：

```yaml
# hub.yaml（示意）
database:
  driver: mysql          # 或 sqlite
  dsn: "mysql+pymysql://hub_app:***@rm-xxx.mysql.rds.aliyuncs.com:3306/beeagent_hub"
  # sqlite 时仍可用 path: ~/.qwenpaw/hub/control.db
```

**验收**：`driver=sqlite` 时行为与今天一致（回归冒烟）。

### 阶段 2 — Schema 与数据迁移（2～3 天）

- 编写 MySQL DDL（InnoDB、`utf8mb4`），去掉 SQLite 专有约束或改写。  
- 一次性迁移脚本：`sqlite → mysqldump/自定义 ETL`，校验行数与抽样用户登录。  
- 双写可选：短窗口「写 SQLite + MySQL，读仍 SQLite」，切读后再停 SQLite 写。

### 阶段 3 — Runtime 访问改造（2～4 天，安全关键）

- **禁止**个人 Runtime / FC 沙箱使用生产库账号。  
- 组织技能 / KB 工具继续只打 **Hub 内网 API**（已有工具方向）；去掉对 `control.db` 文件挂载的依赖。  
- Hub 进程用专用只读写账号；迁移/备份用更高权限账号分离。

### 阶段 4 — FTS / 检索（可并行或后置）

选项：

- A. MySQL `FULLTEXT`（中文需 ngram 解析器，效果要实测）  
- B. 元数据在 RDS，检索仍用本地/侧车索引  
- C. 上 OpenSearch（能力强、运维重）

建议：**先保证元数据与权限在 RDS**，检索可短暂降级，再单独验收中文召回。

### 阶段 5 — 会话可恢复（与控制面可并行）

目标：机器换盘 / Runtime 重建后，用户仍能打开历史对话。

1. 抽象 `SessionStore`：现有 `SafeJSONSession` → `LocalFs`；新增 `OssSessionStore`（或「云盘挂载 working」）。  
2. RDS 增加 `hub_chats`（或等价）索引表：用户、会话 ID、更新时间、`storage_uri`、可选摘要。  
3. 每 turn 仍写对象存储（原子 put）；列表/搜索走 RDS。  
4. 验收：删本地 sessions 目录后，仅凭 OSS+RDS 能拉回对话；进行中的流式不要求跨机续跑。

若不做本阶段，**只迁用户表到 RDS 无法恢复聊天内容**——恢复仍绑定个人 Runtime 磁盘。

### 阶段 6 — 运维与安全加固

- RDS：自动备份、Binlog、可选多 AZ。  
- 账号：`hub_app` 最小权限；无公网。  
- 密钥：DB 密码进 `local/secrets/` 或阿里云凭据，**不进 git**。  
- 演练：从备份恢复；Hub 指向只读副本做只读运维查询（可选）。

---

## 5. 稳定性 / 安全性收益（务实预期）

| 收益 | 说明 |
|------|------|
| 避免单文件损坏 | 对应已出现的 malformed 风险 |
| 备份与恢复 | RDS 自动备份 / 时间点恢复，优于手动拷 `control.db` |
| 访问控制 | VPC + 账号分离；比「宿主机上人人能碰 db 文件」清晰 |
| 多实例 Hub | 为日后多副本控制面打基础（现 SQLite 难水平扩展） |

**不会自动带来**：workspace 数据安全、FC 隔离、对话内容不上盘。那些仍靠 Runtime 文件策略、OSS、沙箱方案。

---

## 6. 风险与回滚

| 风险 | 缓解 |
|------|------|
| SQL 方言漏改导致线上写失败 | 阶段 1 保留 SQLite backend；灰度开关 |
| FTS 中文变差 | 阶段 4 单独验收；可回退检索实现 |
| Runtime 仍假设本地 db 文件 | 阶段 3 必做；否则 bwrap 挂载会空或误连 |
| 迁移窗口账号锁 | 维护公告；先只读再切换 |
| 连接池打满 | 限制 Hub 并发连接；RDS 监控 |

回滚：配置切回 `driver=sqlite` + 保留切换前 SQLite 快照；MySQL 仅作只读对照直至确认。

---

## 7. 建议决策

1. **方向正确**：用户与控制面状态上 RDS MySQL，比继续押注单机 SQLite 更符合「稳定、安全」。  
2. **不要**指望「只买 RDS、改个路径」；必须做 backend 抽象 + 迁移 + Runtime 去文件库依赖。  
3. **与 FC**：可并行，互不阻塞；FC 不直连 RDS（与 Agent 方案一致）。  
4. **采购**：若尚无可用 MySQL，再开 RDS（同地域 VPC）；若已有实例，优先复用独立库名与账号。  
5. **第一步可落地**：阶段 0 基线 + 阶段 1 抽象（仍默认 SQLite），再开 RDS 做阶段 2 演练环境。

---

## 8. 附录：现状表清单（control.db）

`hub_users`, `hub_tenants`, `runtimes`, `tenant_credentials`, `hub_settings`, `hub_schema`,  
`hub_rbac_roles`, `hub_rbac_user_roles`, `hub_rbac_user_quotas`, `hub_rbac_user_overrides`, `hub_rbac_usage_daily`,  
`hub_org_skills`, `hub_org_skill_installs`,  
`hub_org_kbs`, `hub_org_kb_docs`, `hub_org_kb_chunks`, `hub_org_kb_fts*`, `hub_skill_kb_bindings`, `hub_org_kb_customer_grants`, `hub_org_kb_feedback`,  
`hub_audit_events`, `hub_invites`, `hub_invite_batches`,  
`hub_managed_models`, `hub_model_connections`, `hub_model_requests`, `hub_model_runtime_tokens`, `hub_token_budgets`,  
`hub_governance_settings`, `hub_resource_extensions`, …

（以线上 `sqlite3 control.db '.tables'` 为准。）
