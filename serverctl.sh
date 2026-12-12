#!/usr/bin/env bash
# 后台启动 / 查看状态 / 停止
#
#   ./serverctl.sh start     后台启动，PID 记到 logs/server.pid
#   ./serverctl.sh stop      按 PID 停掉
#   ./serverctl.sh status    看有没有在跑，顺便探一下接口
#   ./serverctl.sh restart   先停再起

set -uo pipefail
cd "$(dirname "$0")"

PID_FILE="logs/server.pid"
LOG_FILE="logs/app.log"
mkdir -p logs

is_running() {
    [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

case "${1:-status}" in
start)
    if is_running; then
        echo "已经在跑了，PID $(cat "$PID_FILE")"
        exit 0
    fi
    # setsid 让服务脱离当前终端：
    # 关掉 SSH 窗口，服务也不会跟着死。
    setsid --fork ./start-server.sh
    sleep 3
    # uvicorn 的进程名里带 uvicorn app:app，用 pgrep 找它
    NEW_PID=$(pgrep -f "uvicorn app:app" | head -1)
    if [ -z "$NEW_PID" ]; then
        echo "❌ 启动失败，看日志：tail -20 $LOG_FILE"
        tail -20 "$LOG_FILE" 2>/dev/null
        exit 1
    fi
    echo "$NEW_PID" > "$PID_FILE"
    echo "✅ 已启动，PID $NEW_PID"
    ;;
stop)
    if is_running; then
        PID=$(cat "$PID_FILE")
        kill "$PID" 2>/dev/null
        sleep 2
        kill -9 "$PID" 2>/dev/null
        rm -f "$PID_FILE"
        echo "已停止"
    else
        # 兼容手工起的进程
        pkill -f "uvicorn app:app" 2>/dev/null && echo "已停止（按进程名）" || echo "本来就没在跑"
        rm -f "$PID_FILE"
    fi
    ;;
status)
    if is_running; then
        echo "运行中，PID $(cat "$PID_FILE")"
    else
        echo "没在跑"
        exit 1
    fi
    curl -sS -m 5 http://127.0.0.1:8000/api/health && echo
    ;;
restart)
    "$0" stop
    sleep 1
    "$0" start
    ;;
*)
    echo "用法：$0 {start|stop|status|restart}"
    exit 1
    ;;
esac