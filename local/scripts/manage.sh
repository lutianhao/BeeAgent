#!/usr/bin/env bash
# BeeAgent / QwenPaw Hub 统一管理脚本（宿主机 conda 进程）
#
# 用法（在任意目录执行均可）：
#   ./local/scripts/manage.sh start
#   ./local/scripts/manage.sh stop
#   ./local/scripts/manage.sh restart
#   ./local/scripts/manage.sh status
#   ./local/scripts/manage.sh logs [-f]
#
# 支持两种目录布局：
#   1) 仓库内：<repo>/local  + <repo>/src/qwenpaw   （推荐，clone 即用）
#   2) 兄弟目录：BeeAgent/local + BeeAgent/QwenPaw
#
# 依赖：
#   - conda 环境：qwenpaw
#   - 密钥：local/secrets/*.env（从 *.example 复制）

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# -P：解析软链，避免 BeeAgent/local -> repo/local 时路径算错
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
LOCAL_DIR="$(cd "$SCRIPT_DIR/.." && pwd -P)"
PARENT_DIR="$(cd "$LOCAL_DIR/.." && pwd -P)"

if [[ -d "$PARENT_DIR/src/qwenpaw" || -f "$PARENT_DIR/pyproject.toml" ]]; then
  # local/ 在源码仓库内
  ROOT_DIR="$PARENT_DIR"
  QWENPAW_DIR="${QWENPAW_DIR:-$PARENT_DIR}"
else
  # 旧布局：local 与 QwenPaw 并列
  ROOT_DIR="$PARENT_DIR"
  QWENPAW_DIR="${QWENPAW_DIR:-$ROOT_DIR/QwenPaw}"
fi

CONDA_ENV="${CONDA_ENV:-qwenpaw}"

HUB_HOST="${HUB_HOST:-0.0.0.0}"
HUB_PORT="${HUB_PORT:-8100}"
HUB_CONFIG="${HUB_CONFIG:-$QWENPAW_DIR/hub.yaml}"
FORCE_PUBLIC="${FORCE_PUBLIC:-1}"

RUN_DIR="${RUN_DIR:-$LOCAL_DIR/run}"
LOG_DIR="${LOG_DIR:-$RUN_DIR/logs}"
PID_FILE="${PID_FILE:-$RUN_DIR/qwenpaw-hub.pid}"
LOG_FILE="${LOG_FILE:-$LOG_DIR/qwenpaw-hub.log}"
SECRETS_DIR="${SECRETS_DIR:-$LOCAL_DIR/secrets}"
# Hub data root (control.db + runtimes + org_skills…). Override if relocated.
HUB_DATA_DIR="${HUB_DATA_DIR:-$HOME/.qwenpaw/hub}"
# Daily archives live here; keep BACKUP_RETAIN_DAYS most recent.
BACKUP_DIR="${BACKUP_DIR:-$LOCAL_DIR/backups/hub}"
BACKUP_RETAIN_DAYS="${BACKUP_RETAIN_DAYS:-3}"

mkdir -p "$RUN_DIR" "$LOG_DIR"

info()  { echo -e "${BLUE}[INFO]${NC} $*"; }
ok()    { echo -e "${GREEN}[OK]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()   { echo -e "${RED}[ERR]${NC} $*" >&2; }

load_secrets() {
  # Hub / sync scripts resolve official skills via BEEAGENT_ROOT/local/...
  export BEEAGENT_ROOT="${BEEAGENT_ROOT:-$ROOT_DIR}"
  # Optional Hub bind overrides (e.g. HUB_PORT=8094).
  if [[ -f "$SECRETS_DIR/hub.env" ]]; then
    # shellcheck disable=SC1090
    set -a
    source "$SECRETS_DIR/hub.env"
    set +a
  fi
  if [[ -f "$SECRETS_DIR/deepseek.env" ]]; then
    # shellcheck disable=SC1090
    set -a
    source "$SECRETS_DIR/deepseek.env"
    set +a
  fi
  if [[ -f "$SECRETS_DIR/ark.env" ]]; then
    # shellcheck disable=SC1090
    set -a
    source "$SECRETS_DIR/ark.env"
    set +a
  fi
  if [[ -f "$SECRETS_DIR/oss.env" ]]; then
    # shellcheck disable=SC1090
    set -a
    source "$SECRETS_DIR/oss.env"
    set +a
  fi
}

conda_ready() {
  if ! command -v conda >/dev/null 2>&1; then
    err "未找到 conda，请先安装 Miniconda/Anaconda"
    exit 1
  fi
  # shellcheck disable=SC1091
  source "$(conda info --base)/etc/profile.d/conda.sh"
  if ! conda env list | awk '{print $1}' | grep -qx "$CONDA_ENV"; then
    err "conda 环境不存在: $CONDA_ENV"
    exit 1
  fi
  conda activate "$CONDA_ENV"
}

hub_pid_from_file() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "$pid"
      return 0
    fi
  fi
  return 1
}

hub_pids_by_port() {
  ss -tlnp 2>/dev/null | awk -v p=":$HUB_PORT" '
    index($4, p) {
      if (match($0, /pid=[0-9]+/)) {
        pid=substr($0, RSTART+4, RLENGTH-4)
        print pid
      }
    }' | sort -u
}

is_running() {
  hub_pid_from_file >/dev/null && return 0
  [[ -n "$(hub_pids_by_port)" ]] && return 0
  return 1
}

health_check() {
  # /api/hub/healthz 需要登录；用公开接口判断控制面是否起来
  curl -fsS --max-time 3 "http://127.0.0.1:${HUB_PORT}/api/auth/status" >/dev/null 2>&1 \
    || curl -fsS --max-time 3 "http://127.0.0.1:${HUB_PORT}/" >/dev/null 2>&1
}

show_help() {
  cat << EOF
╔════════════════════════════════════════════════════════════╗
║     BeeAgent / QwenPaw Hub 管理（manage.sh）                ║
╚════════════════════════════════════════════════════════════╝

用法: $0 <命令> [选项]

命令:
  start              启动 QwenPaw Hub（${HUB_HOST}:${HUB_PORT}）
  stop               停止 Hub
  restart            重启 Hub
  status             查看运行状态与健康检查
  logs [-f]          查看日志（-f 跟踪）
  backup             备份 Hub 数据目录（SQLite 在线 .backup + 文件树；默认保留 ${BACKUP_RETAIN_DAYS} 天）
  install-backup-cron  安装每天 02:30 备份 + 03:00 回收站清理 crontab
  purge-org-skills [天数]  物理清理回收站中超过 N 天的软删技能（默认 7）
  sync-users [--dry-run] 按 hub_rbac/user_sync_roster.yaml 重申各用户 RBAC/安装期望
  sync-skills [--force]  先 sync-users，再同步官方 Skills 到全部运行时（推荐）
  provision-defaults 为全部运行时注入 DeepSeek 模型 + web_search/web_fetch
  sync-agents [--force]  （兼容）旧版专家智能体同步；现已改为 Skills
  doctor             检查 conda / 配置 / 端口 / bwrap
  help               显示帮助

环境变量（可选覆盖）:
  CONDA_ENV          默认 qwenpaw
  HUB_HOST           默认 0.0.0.0
  HUB_PORT           默认 8100
  HUB_CONFIG         默认 \$QWENPAW_DIR/hub.yaml
  FORCE_PUBLIC       默认 1（监听非本机时需要）
  QWENPAW_DIR        默认 \$ROOT/QwenPaw
  HUB_DATA_DIR       默认 \$HOME/.qwenpaw/hub
  BACKUP_DIR         默认 \$LOCAL/backups/hub
  BACKUP_RETAIN_DAYS 默认 3

密钥文件:
  $SECRETS_DIR/deepseek.env   # DEEPSEEK_API_KEY=...
  $SECRETS_DIR/hub-admin.txt  # 管理员账号信息

示例:
  $0 start
  $0 status
  $0 logs -f
  $0 restart
  $0 backup
  $0 install-backup-cron
  $0 sync-users
  $0 sync-skills --force
EOF
}

_python_hub() {
  # Prefer repo source tree so local patches apply without reinstall.
  local src="$QWENPAW_DIR/src"
  if [[ -d "$src/qwenpaw" ]]; then
    export PYTHONPATH="${src}${PYTHONPATH:+:$PYTHONPATH}"
  fi
  python3 "$@"
}

do_sync_users() {
  local script="$SCRIPT_DIR/apply_user_sync_roster.py"
  local roster="$LOCAL_DIR/hub_rbac/user_sync_roster.yaml"
  [[ -f "$script" ]] || { err "缺少 $script"; exit 1; }
  [[ -f "$roster" ]] || { err "缺少用户同步清单: $roster"; exit 1; }
  conda_ready
  load_secrets
  info "按用户同步清单重申 RBAC / 组织技能安装: $roster"
  if [[ "${1:-}" == "--dry-run" ]]; then
    _python_hub "$script" --roster "$roster" --dry-run
  else
    _python_hub "$script" --roster "$roster"
  fi
  ok "用户同步清单已应用"
}

do_provision_defaults() {
  local script="$SCRIPT_DIR/provision_runtime_defaults.py"
  [[ -f "$script" ]] || { err "缺少 $script"; exit 1; }
  conda_ready
  load_secrets
  info "为全部 Hub 运行时注入 DeepSeek 默认模型/工具"
  _python_hub "$script"
  ok "DeepSeek 默认配置已同步"
}

do_sync_skills() {
  local force=0
  if [[ "${1:-}" == "--force" || "${1:-}" == "-f" ]]; then
    force=1
  fi
  local script="$SCRIPT_DIR/sync_official_skills.py"
  [[ -f "$script" ]] || { err "缺少 $script"; exit 1; }
  conda_ready
  load_secrets
  # 迭代期：先按 roster 纠正各用户 RBAC，再刷 runtime Skills/工具
  do_sync_users || warn "sync-users 失败（继续尝试 sync-skills）"
  info "同步官方 Skills: $ROOT_DIR/local/official_skills"
  if [[ "$force" -eq 1 ]]; then
    _python_hub "$script" --force
  else
    _python_hub "$script"
  fi
  ok "官方 Skills 已同步；专家 Agent 已停用，默认保持通用智能体"
}

do_sync_agents() {
  # Backward-compatible alias: experts are now Skills on the general agent.
  warn "sync-agents 已弃用，改为 sync-skills（专家能力以 Skill 安装到通用智能体）"
  do_sync_skills "$@"
}

do_doctor() {
  info "ROOT_DIR=$ROOT_DIR"
  info "QWENPAW_DIR=$QWENPAW_DIR"
  info "CONDA_ENV=$CONDA_ENV"
  info "HUB=${HUB_HOST}:${HUB_PORT}"
  info "CONFIG=$HUB_CONFIG"

  [[ -d "$QWENPAW_DIR" ]] && ok "QwenPaw 目录存在" || err "缺少 QwenPaw 目录"
  [[ -f "$HUB_CONFIG" ]] && ok "hub.yaml 存在" || warn "缺少 hub.yaml（将使用默认配置）"
  [[ -f "$SECRETS_DIR/deepseek.env" ]] && ok "deepseek.env 存在" || warn "缺少 deepseek.env"
  [[ -f "$SECRETS_DIR/hub-admin.txt" ]] && ok "hub-admin.txt 存在" || warn "缺少 hub-admin.txt"

  conda_ready
  ok "conda 环境可激活: $CONDA_ENV"
  command -v qwenpaw >/dev/null && ok "qwenpaw CLI: $(command -v qwenpaw)" || err "qwenpaw CLI 不可用"

  if command -v bwrap >/dev/null 2>&1; then
    if bwrap --ro-bind / / --proc /proc --dev /dev --unshare-user --uid 0 --gid 0 true 2>/dev/null; then
      ok "bwrap 可用（Local 隔离）"
    else
      warn "bwrap 存在但 UID map 失败；检查 kernel.apparmor_restrict_unprivileged_userns"
    fi
  else
    warn "未安装 bwrap"
  fi

  if is_running; then
    ok "Hub 进程在运行"
    health_check && ok "healthz 正常" || warn "healthz 未通过"
  else
    warn "Hub 未运行"
  fi
}

do_start() {
  if is_running; then
    warn "Hub 已在运行"
    do_status
    return 0
  fi

  [[ -d "$QWENPAW_DIR" ]] || { err "找不到 QwenPaw: $QWENPAW_DIR"; exit 1; }
  conda_ready
  load_secrets

  # Hub 控制面使用默认 ~/.qwenpaw；清掉租户 runtime 残留环境，避免找错管理员库
  unset QWENPAW_WORKING_DIR QWENPAW_SECRET_DIR QWENPAW_BACKUP_DIR QWENPAW_RUNTIME_ID || true

  if [[ ! -f "$HUB_CONFIG" ]]; then
    warn "未找到 $HUB_CONFIG，将不传 --config"
  fi

  local cmd=(qwenpaw hub --host "$HUB_HOST" --port "$HUB_PORT" --log-level info)
  if [[ -f "$HUB_CONFIG" ]]; then
    cmd+=(--config "$HUB_CONFIG")
  fi
  if [[ "$FORCE_PUBLIC" == "1" && "$HUB_HOST" != "127.0.0.1" && "$HUB_HOST" != "localhost" ]]; then
    cmd+=(--force-public)
  fi

  info "启动: ${cmd[*]}"
  info "日志: $LOG_FILE"
  (
    cd "$QWENPAW_DIR"
    unset QWENPAW_WORKING_DIR QWENPAW_SECRET_DIR QWENPAW_BACKUP_DIR QWENPAW_RUNTIME_ID || true
    nohup "${cmd[@]}" >>"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
  )

  local i
  for i in $(seq 1 40); do
    if health_check; then
      ok "Hub 已启动: http://${HUB_HOST}:${HUB_PORT}/  (本机 http://127.0.0.1:${HUB_PORT}/)"
      # 启动后把官方 Skills 注入所有租户运行时，并停用旧专家 Agent
      do_sync_skills || warn "官方 Skills 同步失败（可稍后执行: $0 sync-skills）"
      do_status
      return 0
    fi
    sleep 0.5
  done

  err "启动超时，请查看日志: $0 logs"
  exit 1
}

do_stop() {
  local stopped=0
  local pid
  if pid="$(hub_pid_from_file)"; then
    info "停止 PID $pid"
    kill "$pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.25
    done
    if kill -0 "$pid" 2>/dev/null; then
      warn "优雅停止超时，强制结束 $pid"
      kill -9 "$pid" 2>/dev/null || true
    fi
    stopped=1
  fi

  local p
  for p in $(hub_pids_by_port); do
    info "停止占用 ${HUB_PORT} 的进程 $p"
    kill "$p" 2>/dev/null || true
    sleep 0.2
    kill -0 "$p" 2>/dev/null && kill -9 "$p" 2>/dev/null || true
    stopped=1
  done

  rm -f "$PID_FILE"
  if [[ "$stopped" -eq 1 ]]; then
    ok "Hub 已停止"
  else
    warn "Hub 本来就没在跑"
  fi
}

do_restart() {
  do_stop || true
  sleep 1
  do_start
}

do_status() {
  echo "──────── QwenPaw Hub 状态 ────────"
  echo "host/port : ${HUB_HOST}:${HUB_PORT}"
  echo "config    : ${HUB_CONFIG}"
  echo "pid file  : ${PID_FILE}"
  echo "log file  : ${LOG_FILE}"

  local pid
  if pid="$(hub_pid_from_file)"; then
    echo -e "process   : ${GREEN}running${NC} (pid=$pid)"
  elif [[ -n "$(hub_pids_by_port)" ]]; then
    echo -e "process   : ${GREEN}running${NC} (port pids=$(hub_pids_by_port | tr '\n' ' '))"
  else
    echo -e "process   : ${RED}stopped${NC}"
  fi

  if health_check; then
    local body
    body="$(curl -fsS --max-time 3 "http://127.0.0.1:${HUB_PORT}/api/auth/status" 2>/dev/null || true)"
    echo -e "health    : ${GREEN}ok${NC}"
    [[ -n "$body" ]] && echo "auth      : $body"
  else
    echo -e "health    : ${RED}unavailable${NC}"
  fi

  if [[ -f "$SECRETS_DIR/hub-admin.txt" ]]; then
    echo "admin     : $SECRETS_DIR/hub-admin.txt"
  fi
  if [[ -f "$SECRETS_DIR/deepseek.env" ]]; then
    echo "deepseek  : key file present"
  else
    echo "deepseek  : key file missing"
  fi
}

do_logs() {
  local follow=0
  if [[ "${1:-}" == "-f" || "${1:-}" == "--follow" ]]; then
    follow=1
  fi
  if [[ ! -f "$LOG_FILE" ]]; then
    warn "日志文件不存在: $LOG_FILE"
    exit 1
  fi
  if [[ "$follow" -eq 1 ]]; then
    tail -n 100 -f "$LOG_FILE"
  else
    tail -n 120 "$LOG_FILE"
  fi
}

_sqlite_online_backup() {
  local src="$1"
  local dest="$2"
  mkdir -p "$(dirname "$dest")"
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$src" ".backup '$dest'"
  else
    # Fallback: copy main file; WAL may lag — prefer installing sqlite3.
    warn "sqlite3 不可用，改用 cp: $src"
    cp -a "$src" "$dest"
  fi
}

do_backup() {
  local stamp retain staging archive
  # Local calendar day so 02:30 Asia/Shanghai cron lands on the new day,
  # not the previous UTC date (which would overwrite yesterday's archive).
  stamp="$(date +%Y%m%d)"
  retain="${BACKUP_RETAIN_DAYS}"
  if ! [[ "$retain" =~ ^[1-9][0-9]*$ ]]; then
    err "BACKUP_RETAIN_DAYS 必须是正整数，当前=$retain"
    exit 1
  fi
  [[ -d "$HUB_DATA_DIR" ]] || { err "Hub 数据目录不存在: $HUB_DATA_DIR"; exit 1; }

  mkdir -p "$BACKUP_DIR"
  staging="$BACKUP_DIR/.staging-hub-$stamp-$$"
  archive="$BACKUP_DIR/hub-$stamp.tar.gz"
  rm -rf "$staging"
  mkdir -p "$staging"

  info "备份 Hub → $archive"
  info "源目录: $HUB_DATA_DIR（在线备份，无需停服）"

  # 1) Consistent SQLite snapshots (control + per-workspace history).
  if [[ -f "$HUB_DATA_DIR/control.db" ]]; then
    _sqlite_online_backup "$HUB_DATA_DIR/control.db" "$staging/control.db"
  fi
  while IFS= read -r -d '' db; do
    local rel dest
    rel="${db#"$HUB_DATA_DIR"/}"
    dest="$staging/$rel"
    _sqlite_online_backup "$db" "$dest"
  done < <(find "$HUB_DATA_DIR" -type f \( -name 'history.db' -o -name 'avatars.sqlite3' \) -print0 2>/dev/null)

  # 2) Rest of the tree (skills zips, memory md, workspaces…); skip live WAL/shm
  #    and replace SQLite files with the snapshots from step 1.
  if command -v rsync >/dev/null 2>&1; then
    rsync -a \
      --exclude 'control.db' \
      --exclude 'control.db-wal' \
      --exclude 'control.db-shm' \
      --exclude 'history.db' \
      --exclude 'history.db-wal' \
      --exclude 'history.db-shm' \
      --exclude 'avatars.sqlite3' \
      --exclude 'avatars.sqlite3-wal' \
      --exclude 'avatars.sqlite3-shm' \
      --exclude '*/.cache/**' \
      --exclude '*/node_modules/**' \
      --exclude '*/tmp/**' \
      "$HUB_DATA_DIR"/ "$staging"/
  else
    warn "rsync 不可用，使用 tar 拷贝（仍排除 WAL/shm）"
    tar -C "$HUB_DATA_DIR" \
      --exclude='control.db' \
      --exclude='control.db-wal' \
      --exclude='control.db-shm' \
      --exclude='history.db' \
      --exclude='history.db-wal' \
      --exclude='history.db-shm' \
      --exclude='avatars.sqlite3' \
      --exclude='*/.cache' \
      --exclude='*/node_modules' \
      --exclude='*/tmp' \
      -cf - . | tar -C "$staging" -xf -
  fi

  # Re-assert sqlite snapshots after rsync (in case exclude missed a path).
  if [[ -f "$HUB_DATA_DIR/control.db" ]]; then
    _sqlite_online_backup "$HUB_DATA_DIR/control.db" "$staging/control.db"
  fi

  tar -C "$staging" -czf "$archive.tmp" .
  mv -f "$archive.tmp" "$archive"
  rm -rf "$staging"

  # 3) Rolling retention: keep only the newest N daily archives.
  mapfile -t old_archives < <(
    ls -1t "$BACKUP_DIR"/hub-*.tar.gz 2>/dev/null || true
  )
  if ((${#old_archives[@]} > retain)); then
    local i
    for ((i = retain; i < ${#old_archives[@]}; i++)); do
      info "删除过期备份: ${old_archives[$i]}"
      rm -f "${old_archives[$i]}"
    done
  fi

  ok "备份完成: $archive ($(du -h "$archive" | awk '{print $1}'))"
  info "保留最近 ${retain} 份；目录: $BACKUP_DIR"
  ls -lh "$BACKUP_DIR"/hub-*.tar.gz 2>/dev/null || true
}

do_install_backup_cron() {
  local backup_line purge_line backup_marker purge_marker tmp
  backup_marker="# beeagent-hub-backup"
  purge_marker="# beeagent-hub-purge-org-skills"
  backup_line="30 2 * * * HUB_DATA_DIR='$HUB_DATA_DIR' BACKUP_DIR='$BACKUP_DIR' BACKUP_RETAIN_DAYS='$BACKUP_RETAIN_DAYS' '$SCRIPT_DIR/manage.sh' backup >>'$LOG_DIR/hub-backup.log' 2>&1 $backup_marker"
  purge_line="0 3 * * * HUB_DATA_DIR='$HUB_DATA_DIR' '$SCRIPT_DIR/manage.sh' purge-org-skills 7 >>'$LOG_DIR/hub-purge-org-skills.log' 2>&1 $purge_marker"
  tmp="$(mktemp)"
  crontab -l 2>/dev/null \
    | grep -v "$backup_marker" \
    | grep -v "$purge_marker" >"$tmp" || true
  echo "$backup_line" >>"$tmp"
  echo "$purge_line" >>"$tmp"
  crontab "$tmp"
  rm -f "$tmp"
  ok "已安装每日 02:30 备份 + 03:00 回收站清理 crontab"
  info "备份日志: $LOG_DIR/hub-backup.log（保留 ${BACKUP_RETAIN_DAYS} 天）"
  info "清理日志: $LOG_DIR/hub-purge-org-skills.log（软删超过 7 天）"
  crontab -l | grep -E 'beeagent-hub-(backup|purge-org-skills)' || true
}

do_purge_org_skills() {
  local days="${1:-7}"
  if ! [[ "$days" =~ ^[1-9][0-9]*$ ]]; then
    err "天数须为正整数，当前=$days"
    exit 1
  fi
  conda_ready
  load_secrets
  info "清理回收站中超过 ${days} 天的组织技能…"
  HUB_DATA_DIR="$HUB_DATA_DIR" python - <<PY
from pathlib import Path
import os
from qwenpaw.hub.org_skills.service import OrgSkillsService
db = Path(os.environ.get("HUB_DATA_DIR", str(Path.home() / ".qwenpaw/hub"))) / "control.db"
svc = OrgSkillsService(db)
purged = svc.purge_deleted(older_than_days=int("${days}"))
print(f"purged={len(purged)} ids={purged}")
PY
  ok "回收站清理完成（保留天数=${days}）"
}

cmd="${1:-help}"
shift || true

case "$cmd" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_restart ;;
  status)  do_status ;;
  logs)    do_logs "$@" ;;
  backup)  do_backup ;;
  install-backup-cron) do_install_backup_cron ;;
  purge-org-skills) do_purge_org_skills "$@" ;;
  sync-users) do_sync_users "$@" ;;
  sync-skills) do_sync_skills "$@" ;;
  provision-defaults) do_provision_defaults ;;
  sync-agents) do_sync_agents "$@" ;;
  doctor)  do_doctor ;;
  help|--help|-h) show_help ;;
  *)
    err "未知命令: $cmd"
    show_help
    exit 1
    ;;
esac
