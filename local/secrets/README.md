# Secrets（本机配置）

本目录是 BeeAgent 布局下的**真实密钥位置**。  
`beeagent` **私有分支**会跟踪多数密钥，便于 `git pull` 后直接启动；**不要把含密钥的分支公开发布**。

## pull 后要跑通：额外一步

| 必补项 | 原因 | 怎么做 |
|--------|------|--------|
| **DeepSeek API Key** | GitHub Push Protection 拦截，`deepseek.env` **未入库** | 复制模板后填入真实 key（见下） |

```bash
cd /path/to/BeeAgent   # 或本机 QwenPaw 仓库根
cp local/secrets/deepseek.env.example local/secrets/deepseek.env
# 编辑 local/secrets/deepseek.env，写入：
#   DEEPSEEK_API_KEY=sk-...
```

缺这一步时，`manage.sh` / Hub 常会报 `deepseek : key file missing`，模型对话跑不通；**RDS / Hub 账号等其余密钥 pull 后已有**。

（若日后在 GitHub 对该密钥点 Allow secret，可再把 `deepseek.env` 提交进私有分支。）

## 文件一览

| 文件 | 是否在 git | 用途 |
|------|------------|------|
| `deepseek.env` | **否（需自建）** | `DEEPSEEK_API_KEY=…`，Hub / 运行时默认模型 |
| `deepseek.env.example` | 是 | 模板 |
| `hub-admin.txt` | 是 | 超管账号备忘 |
| `hub.env` / `ark.env` 等 | 是 | Hub / 方舟等覆盖 |
| `oss.env.example` / `oss.env.pending` | 是 | 阿里云 OSS |
| `rds.env` | 是 | 阿里云 RDS MySQL；配合 `scripts/rds_proxy.py` |
| `rds.env.example` | 是 | RDS 模板 |

## 启停

请用仓库根的 `bash local/scripts/manage.sh …`（会加载**本目录**）。  
若只执行子路径脚本且 secrets 不全，容易误报缺 key。
