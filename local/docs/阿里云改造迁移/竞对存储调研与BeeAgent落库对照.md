# 竞对存储调研与 BeeAgent 落库对照

> 问题：本地 DB、本地路径、本地动态配置是否都应上云？竞对一般怎么管？  
> 关联：[Hub控制面迁RDS-MySQL方案.md](./Hub控制面迁RDS-MySQL方案.md)  
> 日期：2026-11-28

---

## 1. 结论先说

你的方向对：**凡是「丢了就无法恢复账号 / 对话 / 权限 / 组织资产」的状态，都应离开单机盘**，进云上托管存储。

但行业**不是「全部塞进一个 MySQL」**，而是分层：

| 层级 | 典型落点 | 例子 |
|------|----------|------|
| 控制面元数据 | 云 SQL（Postgres/MySQL） | 用户、租户、权限、对话索引 |
| 对话正文 / 检查点 | SQL 行 **或** 对象存储 + 索引 | 消息、agent 状态快照 |
| 文件与产物 | OSS / S3 | 上传、报表、附件 |
| 热状态 | Redis | 限流、去重、进行中任务、WS 协调 |
| 执行沙箱工作区 | 短生命周期盘 / VM / FC | 跑代码时的临时目录，**可回收** |
| 密钥 | KMS / Secrets Manager / 加密库 | API Key，不进明文配置文件 |

**BeeAgent 现状**更接近「单机一体机」：控制面 SQLite + 每人一块本地 working 盘；上云应 **分阶段、分层**，而不是一次把 1GB+ runtime 树全灌进 RDS。

---

## 2. 竞对怎么存（公开架构摘要）

### 2.1 Dify（Agent / 工作流平台）

| 组件 | 用途 |
|------|------|
| **PostgreSQL**（也支持 MySQL 兼容） | 账号、租户、应用、工作流、知识库元数据等持久业务 |
| **Redis** | 缓存、对话 pub/sub、Celery 队列 |
| **对象存储**（S3 / 阿里云 OSS 等） | 上传文件、租户密钥材料等 |
| **Sandbox 服务** | Agent 跑 shell 的隔离工作区（与主库分离） |

要点：控制面与文件分离；执行环境可丢，业务库不可丢。

### 2.2 扣子 / Coze Studio（开源版可见栈）

| 组件 | 用途 |
|------|------|
| **MySQL** | 用户、配置、工作区等核心业务 |
| **Redis** | 缓存、会话/检查点类热数据 |
| **MinIO/S3** | 文件与二进制 |
| **ES + 向量库（Milvus 等）** | 知识检索 |
| 消息队列 | 异步任务 |

要点：生产默认就是「云 SQL + 对象存储 + 缓存」，不是单文件 SQLite。

### 2.3 Open WebUI

| 组件 | 用途 |
|------|------|
| 默认 **SQLite** | 单机：用户 + **聊天消息也在库里** |
| 扩展部署强制 **PostgreSQL** | 多实例不能共用 SQLite 写 |
| **Redis** | WebSocket / 协调 |
| **共享盘或 S3** | 上传文件 |
| 向量库 | RAG |

要点：对话正文进 DB 是他们的默认模型；一上多副本就必须 Postgres + 共享存储。

### 2.4 LibreChat

| 组件 | 用途 |
|------|------|
| **MongoDB** | 用户、对话、预设、设置 |
| Meilisearch | 对话搜索 |
| 共享 volume / 可选 Redis | 上传文件；跨副本续答 |

要点：会话文档型存储；文件不进库。

### 2.5 LangGraph（Agent 运行时）

| 组件 | 用途 |
|------|------|
| **Checkpointer**（Postgres / SQLite） | 线程级图状态：续跑、人机协同、容错 |
| **Store** | 跨线程长期记忆 |
| 内存 Saver | 仅开发，**重启即丢** |

要点：明确区分「线程检查点」与「长期记忆」；生产用 Postgres，不用 MemorySaver。

### 2.6 Cursor Cloud Agent（对照「执行 vs 状态」）

| 数据 | 落点 | 生命周期 |
|------|------|----------|
| 运行时工作区（克隆仓库、构建） | 隔离 **VM 盘** | 空闲回收 |
| 对话 / 产物 | **服务端持久化** | 默认可长期保留 |
| 密钥 | 加密凭据库 | 用户删除为止 |
| 本地 Agent SDK | 默认可 SQLite/JSONL；可换自定义 store | 进程可恢复 |

要点：**执行盘可扔；对话与密钥必须云端持久。** 与「FC 沙箱不落业务库」一致。

### 2.7 OpenAI Assistants / Threads（托管）

- Thread 消息历史在服务端；
- 文件进 Files / Vector Store；
- 开发者不自己管本地 `sessions/*.json`。

---

## 3. 行业共性（可当成设计原则）

1. **控制面（人、租户、权限、计费）→ 云 SQL**，多副本场景禁止单机 SQLite。  
2. **对话可恢复 → 必须有持久层**（SQL 文档行，或 OSS 对象 + SQL 索引）。  
3. **大文件 / 附件 → 对象存储**，库里只留 URI。  
4. **进行中的流式 turn → 内存 + Redis/重连**；崩溃可丢本 turn，不可丢历史。  
5. **沙箱 / 工具执行工作区 → 短命**；不作为唯一真相源。  
6. **密钥 → 专用机密存储**，不散落在可提交配置里。  
7. **动态业务配置**（功能开关、模型路由、RBAC）→ 进库或配置中心；机器本地只留「如何连上云」的引导配置。

---

## 4. BeeAgent / Hub 现状盘点

根路径：`~/.qwenpaw/hub/`（个人 Runtime 在 `runtimes/personal-*/`）。

### A. 本地 DB（应优先上云 → RDS）

| 位置 | 存什么 | 丢了会怎样 |
|------|--------|------------|
| `control.db` | 用户、租户、Runtime 元数据、RBAC、组织技能/KB 元数据、审计、邀请、模型预算等 | **无法登录 / 权限错乱 / 组织市场没了** |
| 曾出现 `control.db.malformed-*` | — | 已证明单机 SQLite 有损坏风险 |

体量目前很小（约数百 KB～1MB 级），迁 RDS **性价比高**。

### B. 本地路径（要「上云可恢复」，但形态多为对象存储/云盘）

| 位置 | 存什么 | 丢了会怎样 |
|------|--------|------------|
| `runtimes/*/working/workspaces/*/sessions/**/*.json` | 会话正文、`agent.state` | **对话无法恢复** |
| `.../chats.json` | 会话列表元数据 | 列表丢，文件或仍在 |
| `.../deliverables/`、工具产物 | 报表、xlsx 等 | 交付物丢 |
| `org_skills/`、`org_kb/` 包体/原文 | 技能包、知识原文 | 市场/检索内容丢（元数据在 DB） |
| `skill_pool/`、`plugins/` | 本地技能池与插件安装 | 需重装/再同步 |
| `runtimes/*/secrets/providers/...` | 模型 Key 等 | 无法调模型 |
| `working/` 整体（本机约数十 MB～上 GB） | 上述集合 | 等于丢个人空间 |

### C. 本地动态配置（多数应进库或配置服务）

| 位置 | 存什么 | 说明 |
|------|--------|------|
| `working/config.json` | 安全开关、模型默认、大量运行时配置 | 控制台可改；**属动态业务配置** |
| `working/settings.json` | UI/偏好类 | 偏用户偏好 |
| `workspaces/*/agent.json` | Agent 定义、工具开关 | 动态；跟技能/专家配置相关 |
| `governance/` | 治理策略 | 安全策略，应可中心化 |
| `token_usage.json` | 用量 | 可进库做配额 |
| `channel_state/` | 频道状态 | 有频道才关键 |
| 仓库 `local/secrets/*.env` | DeepSeek 等 | 应进密钥系统；Hub 进程注入 |

### D. 不必当「业务真相源」上云 SQL 的

| 位置 | 原因 |
|------|------|
| `filesystem/`（bwrap 根） | 隔离用骨架 |
| `tmp/`、日志 | 可重建 |
| FC/本机沙箱执行中的临时目录 | 短命，对标 Cursor VM / Dify sandbox |
| `node_modules` / `.pylibs` 缓存 | 可重建 |

---

## 5. 对照你的理解：「是不是都该上云？」

| 你的说法 | 判断 | 细化 |
|----------|------|------|
| 本地 DB 信息应上云 | **是** | → **RDS MySQL/Postgres**（控制面） |
| 本地路径信息应上云 | **要可恢复，但不等于进 SQL** | 会话/产物 → **OSS**；可选云盘镜像整个 `working`（重） |
| 本地动态配置应上云 | **大部分是** | `config.json` / `agent.json` / 治理 / 偏好 → **RDS 或配置中心**；机器上只留 DSN、地域、密钥引用 |
| 全部进同一个 RDS | **不推荐** | 与 Dify/Coze/OpenWebUI 扩展部署一致：SQL + OSS + Redis 三件套 |

一句话：  
**「上云」= 离开单机单点；「上 RDS」只覆盖结构化控制面 +（可选）消息行；文件与大 JSON 检查点走 OSS 更划算。**

---

## 6. 推荐目标架构（贴合竞对 + 阿里云）

```text
┌─────────────────────────────────────────────────────────┐
│  Hub 控制面（可多实例）                                  │
│    RDS MySQL ── 用户/租户/RBAC/Runtime元数据/组织技能索引 │
│                 对话索引、动态配置、配额/审计               │
│    Redis ────── 限流、去重、进行中任务、可选 pub/sub       │
│    OSS ──────── 会话 JSON、附件、org 技能包、KB 原文      │
│    KMS/密钥 ─── DEEPSEEK 等（不进 git）                   │
└─────────────────────────────────────────────────────────┘
              │ 调度工具执行（可选）
              ▼
┌─────────────────────────────────────────────────────────┐
│  FC Agent 沙箱 / 本机 bwrap Runtime                      │
│    短命工作区：跑代码、临时文件（可回收）                 │
│    不直连生产 RDS（与 Agent 服务方案一致）               │
└─────────────────────────────────────────────────────────┘
```

与竞对映射：Dify/Coze 的 PG/MySQL+OSS+Redis；Cursor 的「对话云端 + 执行盘短命」；LangGraph 的 checkpointer。

---

## 7. 落地优先级（建议）

| 优先级 | 内容 | 云落点 | 恢复价值 |
|--------|------|--------|----------|
| P0 | `control.db` 全表 | RDS | 账号/权限/组织 |
| P0 | 会话 JSON + chats 索引 | OSS + RDS 索引 | 续聊 |
| P1 | `config.json` / `agent.json` / 治理 / 偏好 | RDS（按 user/runtime 存 JSON） | 换机配置一致 |
| P1 | 模型与 Hub 密钥 | 密钥服务 + 注入 | 安全 |
| P2 | deliverables / 上传 | OSS | 交付物 |
| P2 | org_skills / org_kb 包体 | OSS（元数据已在库） | 组织资产完整 |
| P3 | 整盘 working 热备 | 云盘快照 | 运维兜底，非主路径 |
| — | 沙箱临时目录 | 不持久 | — |

---

## 8. 和「只迁用户表」的差距

只迁用户/租户到 RDS：

- ✅ 登录与权限更稳；  
- ❌ 对话仍绑本机 `sessions/`；  
- ❌ `config.json` 等仍绑本机；  
- ❌ 换机 = 空工作区。

要达到竞对「可恢复」体验，至少 **P0：RDS 控制面 + OSS 会话**。

---

## 9. 参考链接

- Dify 环境变量（DB / Redis / OSS）：https://github.com/langgenius/dify-docs  
- Open WebUI 扩展部署（Postgres + Redis + 共享存储）：https://docs.openwebui.com/enterprise/deployment/  
- Open WebUI DB schema（含 chat message 表）：https://docs.openwebui.com/reference/database-schema/  
- LangGraph Persistence：https://docs.langchain.com/oss/python/langgraph/persistence  
- Cursor Cloud Agent 数据分层：https://cursor.com/docs/cloud-agent/security  
- 阿里云 FC Agent 沙箱：https://help.aliyun.com/zh/functioncompute/sandbox-function/  
- 内部方案：[Hub控制面迁RDS-MySQL方案.md](./Hub控制面迁RDS-MySQL方案.md)、[Agent服务方案(1).html](./Agent服务方案(1).html)
