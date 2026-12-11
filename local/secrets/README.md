# Secrets（本机配置，勿提交真实密钥）

本目录在 **BeeAgent 兄弟布局**下通常只放 `.example`；真实密钥在仓库根的  
[`../../local/secrets/`](../../local/secrets/)（见该目录 README）。

若 QwenPaw 自成一体（`local/` 在本仓库内），则从 example 复制后填写：

```bash
cp local/secrets/deepseek.env.example local/secrets/deepseek.env
cp local/secrets/ark.env.example local/secrets/ark.env
cp local/secrets/hub.env.example local/secrets/hub.env
cp local/secrets/hub-admin.txt.example local/secrets/hub-admin.txt
cp hub.yaml.example hub.yaml   # 仓库根目录
```

`manage.sh` 会加载**脚本旁**的 `local/secrets/`：  
BeeAgent 布局请用 `BeeAgent/local/scripts/manage.sh`，不要用本仓库这份脚本去找密钥。
