#!/bin/bash
# 对标账号数据拉取 — 一键运行脚本
set -e

cd "$(dirname "$0")"

# 检查 .env
if [ ! -f .env ]; then
    echo "[!] 请先配置 .env 文件: cp .env.example .env"
    exit 1
fi

# 检查 Chrome 远程调试
if ! curl -s http://localhost:9222/json/version > /dev/null 2>&1; then
    echo "[*] Chrome 远程调试未启动，正在启动..."
    bash start_chrome.sh
fi

# 检查 Python 依赖
if ! python3 -c "import playwright" 2>/dev/null; then
    echo "[*] 安装 Python 依赖..."
    pip3 install -r requirements.txt
    python3 -m playwright install chromium
fi

# 运行
echo "[*] 开始拉取数据..."
echo "================================================"
python3 main.py
echo "================================================"
echo "[+] 完成"
