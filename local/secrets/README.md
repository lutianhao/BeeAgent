# Secrets（本机配置）

本目录是 BeeAgent 布局下的**真实密钥位置**。  
当前 `beeagent` 私有分支会跟踪多数密钥，便于 `git pull` 后直接启动；**不要把含密钥的分支公开发布**。

说明：`deepseek.env` 会被 GitHub Push Protection 拦截，默认不入库；需要时在本机保留，或在 GitHub 对该密钥点「Allow secret」后再单独提交。

```bash
# 从 QwenPaw 侧 example 复制（若尚未创建）
cp ../QwenPaw/local/secrets/deepseek.env.example ./deepseek.env
cp ../QwenPaw/local/secrets/hub-admin.txt.example ./hub-admin.txt
# 再编辑填入真实值
```

| 文件 | 用途 |
|------|------|
| `deepseek.env` | `DEEPSEEK_API_KEY=…`，Hub / 运行时默认模型 |
| `hub-admin.txt` | 超管账号备忘（username / password / url） |
| `hub.env` / `ark.env` 等 | 可选覆盖 |
| `oss.env` | 阿里云 OSS（从 `oss.env.example` 复制）；Bucket `beeagent-bucket` / 广州 |
| `rds.env` | 阿里云 RDS MySQL（从 `rds.env.example` 复制）；配合 `scripts/rds_proxy.py` |

**注意**：启停请用仓库根的 `bash local/scripts/manage.sh …`，它会加载**本目录**。  
若执行 `QwenPaw/local/scripts/manage.sh`，会去读 `QwenPaw/local/secrets/`（通常只有 `.example`），从而误报 `deepseek : key file missing`。
