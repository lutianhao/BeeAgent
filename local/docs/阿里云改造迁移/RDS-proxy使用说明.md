# RDS Proxy 使用说明（RAM 子账号）

Hub 控制面迁库前，先用本机 **`local/scripts/rds_proxy.py`** 当运维 client：测通、建库、查表、执行 SQL。  
**不改** Hub 业务代码；密码只放 `local/secrets/rds.env`（已 gitignore）。

---

## 1. 你需要回填给我的信息（最小包）

| 项 | 说明 | 你怎么取（控制台） |
|----|------|-------------------|
| **地域** | 如 `华南3（广州）` | 顶部地域切换器 |
| **实例 ID** | 如 `rm-bp1xxxxx` | **云数据库 RDS** → 实例列表 |
| **内网地址** | `rm-xxx.mysql.rds.aliyuncs.com` | 实例 → **数据库连接** → 内网地址 |
| **外网地址** | 仅本机不在 VPC 时临时用 | 同上 → 申请/开启外网 → 外网地址 |
| **端口** | 一般 `3306` | 数据库连接页 |
| **库名** | 建议 `beeagent_hub` | **账号管理 / 数据库管理** 里创建，或我这边 `ensure-db` |
| **业务账号** | 建议 `hub_app` | **账号管理** → 创建账号 → 授权该库读写 |
| **密码** | 强密码 | 创建时设定；**私下发**，勿贴公开群 |
| **白名单** | 本机出口 IP 或 VPC 网段 | 实例 → **数据安全性** → 白名单 |
| **本机是否同 VPC** | 是 / 否 | 决定用内网还是外网 |

复制填空发我即可：

```text
【地域】
【实例ID】
【内网地址】
【外网地址】（没有就写无）
【端口】3306
【库名】beeagent_hub
【用户】hub_app
【密码】（私下）
【白名单已加本机出口IP】是/否  IP=______
【本机同VPC】是/否
```

---

## 2. RAM 子账号：控制台怎么点

1. 登录 [阿里云控制台](https://home.console.aliyun.com/)（RAM 子用户）。  
2. 搜索进入 **云数据库 RDS**。  
3. 选对 **地域** → 打开目标实例。  
4. **数据库连接**：复制内网 / 外网地址、端口。  
5. **账号管理**：创建 `hub_app`（或把已有账号名发我）；权限至少对该库 **读写**（迁移阶段可临时 DDL）。  
6. **数据库管理**：创建 `beeagent_hub`（字符集 `utf8mb4`），或留空让 proxy `ensure-db`。  
7. **数据安全性 → 白名单设置**：  
   - Hub 若在同 VPC ECS：加 VPC 网段或 ECS 私网 IP。  
   - Hub 仍在本机 / NUC：查本机公网出口 IP，临时加入；**测通后生产应关掉公网或收紧白名单**。  
8. 若列表里看不到 RDS：找主账号给 RAM 开权限（至少 `AliyunRDSReadOnlyAccess` 看信息；建账号/改白名单需要更高，如 `AliyunRDSFullAccess` 或自定义策略）。

### 本机出口 IP（加白名单用）

在 **跑 Hub 的这台机器** 上：

```bash
curl -sS https://api.ipify.org && echo
# 或
curl -sS https://ifconfig.me && echo
```

把输出 IP 加到 RDS 白名单。

---

## 3. 本机配置

```bash
cd /opt/beeagent
cp local/secrets/rds.env.example local/secrets/rds.env
# 编辑填写 RDS_HOST / RDS_PORT / RDS_DATABASE / RDS_USER / RDS_PASSWORD
```

---

## 4. Proxy 命令

```bash
cd /opt/beeagent

# 连通性
python3 local/scripts/rds_proxy.py ping

# 版本 / 当前用户 / 关键变量
python3 local/scripts/rds_proxy.py status

# 库与表
python3 local/scripts/rds_proxy.py databases
python3 local/scripts/rds_proxy.py ensure-db
python3 local/scripts/rds_proxy.py tables

# 只读查询
python3 local/scripts/rds_proxy.py query "SHOW TABLES"
python3 local/scripts/rds_proxy.py describe some_table

# 写操作必须带 --yes
python3 local/scripts/rds_proxy.py exec --yes "CREATE TABLE smoke(id INT PRIMARY KEY)"
python3 local/scripts/rds_proxy.py import-sql --yes /path/to/schema.sql

# 导出空结构
python3 local/scripts/rds_proxy.py dump-schema -o /tmp/beeagent_hub_schema.sql
```

依赖：系统已装 `mysql` / `mysqldump`（本机已有）。

---

## 5. 线上 RDS + 云侧自动备份（已落地）

| 层 | 做法 |
|----|------|
| **实时控制面** | Hub `store.driver: mysql`，直连广州 RDS `beeagent_hub`（`local/secrets/rds.env`） |
| **会话 / 技能包 / KB 原文 / 工作区文件** | RDS 表 `hub_fs_objects`（双写：本机文件 + 云库）；`rds-sync-content` 可回灌 |
| **备份** | 用 **RDS 控制台/API 自动备份 + 日志备份（PITR）**，不要依赖本机 mysqldump cron |
| **本机 dump** | 仅应急导出：`rds-dump`（已从默认 cron 移除） |

```bash
cd /opt/beeagent

./local/scripts/manage.sh rds-ping
./local/scripts/manage.sh rds-migrate --verify   # 可选校验

# 会话/组织技能包/KB/工作区 → hub_fs_objects（排除 venv/cache；单文件默认 ≤16MB）
./local/scripts/manage.sh rds-sync-content --all
./local/scripts/manage.sh rds-sync-content --stats

# 云侧备份策略（无 AK 时看控制台步骤）
./local/scripts/manage.sh rds-backup-policy console-hint
# 有 RAM AK（local/secrets/aliyun.env）时：
./local/scripts/manage.sh rds-backup-policy status
./local/scripts/manage.sh rds-backup-policy ensure --retention 14

./local/scripts/manage.sh remove-rds-dump-cron    # 去掉本机 dump 轮询
./local/scripts/manage.sh restart                 # 加载 mysql 驱动
```

脚本：

| 脚本 | 作用 |
|------|------|
| `sql/beeagent_hub_schema_mysql.sql` | 控制面 MySQL DDL |
| `sql/beeagent_hub_content_mysql.sql` | 内容表 `hub_fs_objects` DDL |
| `rds_migrate_control.py` | 历史 SQLite 控制面灌数 |
| `rds_sync_content.py` | 会话/工作区/技能包/KB → RDS |
| `rds_backup_policy.py` | 云自动备份策略 |
| `rds_backup.py` | 应急 mysqldump |
| `rds_proxy.py` | 运维探测 |

相关文档：

- [P0上云申请清单.md](./P0上云申请清单.md)  
- [Hub控制面迁RDS-MySQL方案.md](./Hub控制面迁RDS-MySQL方案.md)
