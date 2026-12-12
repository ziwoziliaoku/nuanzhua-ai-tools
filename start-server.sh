#!/usr/bin/env bash
# 在服务器上启动网页版服务
#
# 和 Windows 上的 start-web.bat 干的是同一件事，但有三处必须不一样：
#   1. 绑定 0.0.0.0 而不是 127.0.0.1 —— 127 只有本机能访问，别人连不上
#   2. 用 .venv 里的 Python，不碰系统 Python —— 系统 Python 被动过会牵连别的程序
#   3. 环境变量从 .env 读，不写死在代码和命令里 —— 免得 key 跟着命令进历史记录

set -euo pipefail

# 不管从哪个目录调用，都切到脚本所在目录
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    echo "❌ 找不到 .venv/bin/python"
    echo "   先建虚拟环境：python3 -m venv .venv"
    echo "   再装依赖：    .venv/bin/pip install -r requirements.txt"
    exit 1
fi

if [ ! -f .env ]; then
    echo "⚠️  没有找到 .env，服务能起来但生成功能会报「没有读到 ARK_API_KEY」"
    echo "   需要生成功能就先：cp .env.example .env，然后填上 key"
fi

# set -a：后面所有变量都自动 export 给子进程
# set +a：读完恢复原状，免得影响后面的逻辑
if [ -f .env ]; then
    set -a
    # shellcheck disable=SC1091
    . ./.env
    set +a
fi

PORT="${PORT:-8000}"

echo "启动中…  端口 $PORT  日志 logs/app.log"
cd web
# exec：让 uvicorn 顶替当前 shell 成为主进程，
# 这样 kill 这个脚本的 PID 就能停掉服务，不用再找子进程
exec ../.venv/bin/python -m uvicorn app:app --host 0.0.0.0 --port "$PORT" >> ../logs/app.log 2>&1