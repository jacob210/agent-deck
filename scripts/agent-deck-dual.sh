#!/usr/bin/env bash
# 启动两个隔离的设备会话，并让 Web 配置页互相切换。
# start 会接管各自型号；status 不写屏；stop 仅停止本脚本命名的会话。
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
n4_port="${AGENT_DECK_N4_PORT:-8766}"
n4pro_port="${AGENT_DECK_N4PRO_PORT:-8765}"
action="${1:-start}"

if [[ ! "$n4_port" =~ ^[0-9]{4,5}$ || ! "$n4pro_port" =~ ^[0-9]{4,5}$ ]] \
  || (( 10#$n4_port < 1024 || 10#$n4_port > 65535 || 10#$n4pro_port < 1024 || 10#$n4pro_port > 65535 || 10#$n4_port == 10#$n4pro_port )); then
  echo "需要两个不同的有效本机端口。"
  exit 2
fi

case "$action" in
  start|stop|status) ;;
  *) echo "用法：$0 [start|stop|status]"; exit 2 ;;
esac

check_port() {
  local model="$1" port="$2"
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 \
    && ! tmux has-session -t "=agent-deck-dual-$model" 2>/dev/null; then
    echo "端口 $port 已被其他服务占用；请为 $model 指定空闲端口。" >&2
    exit 1
  fi
}

if [[ "$action" == start ]]; then
  check_port n4pro "$n4pro_port"
  check_port n4 "$n4_port"
fi

run_model() {
  local model="$1" port="$2" peer_port="$3"
  local args=("$action")
  if [[ "$action" == start ]]; then
    args+=(--device-profile "$model" --peer-device-port "$peer_port")
    if [[ "$model" == n4 || "${AGENT_DECK_DUAL_PREVIEW:-0}" == 1 ]]; then
      args+=(--disable-log-file)
    fi
    if [[ "${AGENT_DECK_DUAL_PREVIEW:-0}" == 1 ]]; then
      args+=(--disable-hardware-renderer)
    fi
  fi
  AGENT_DECK_TMUX_SESSION="agent-deck-dual-$model" AGENT_DECK_HOST=127.0.0.1 \
    AGENT_DECK_PORT="$port" "$script_dir/agent-deckd-tmux.sh" "${args[@]}"
}

run_model n4pro "$n4pro_port" "$n4_port"
run_model n4 "$n4_port" "$n4pro_port"
