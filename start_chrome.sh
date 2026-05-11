#!/bin/bash
# 启动 Chrome 并开启远程调试端口 (macOS)
# 使用专属 profile 以绕过 Chrome 安全限制

# 自动检测 Chrome 路径
CHROME_PATH=""
for candidate in \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    "/Applications/Google Chrome regular.app/Contents/MacOS/Google Chrome" \
    "/Applications/Chromium.app/Contents/MacOS/Chromium" \
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"; do
    if [ -f "$candidate" ]; then
        CHROME_PATH="$candidate"
        break
    fi
done
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CHROME_PROFILE="$SCRIPT_DIR/data/chrome-profile"

if [ ! -f "$CHROME_PATH" ]; then
    echo "未找到 Chrome，请确认已安装 Google Chrome"
    exit 1
fi

# 检查是否已就绪
if curl -s http://localhost:9222/json/version > /dev/null 2>&1; then
    echo "[*] Chrome 远程调试已在运行 (端口 9222)"
    echo "    $(curl -s http://localhost:9222/json/version | python3 -c 'import sys,json;print(json.load(sys.stdin).get("Browser",""))' 2>/dev/null)"
    exit 0
fi

# 检查是否有 Chrome 在运行
RUNNING_PID=$(pgrep -f "Google Chrome" 2>/dev/null | head -1)
if [ -n "$RUNNING_PID" ]; then
    echo "[!] Chrome 已在运行但未开启调试端口，正在退出..."
    pkill -9 -f "Google Chrome" 2>/dev/null
    sleep 2
fi

# 确保 profile 目录存在
if [ ! -d "$CHROME_PROFILE" ]; then
    echo "[!] 未找到 Chrome profile: $CHROME_PROFILE"
    echo "    首次运行需要先复制你的 Chrome profile:"
    echo "    cp -R ~/Library/Application\ Support/Google/Chrome/ $CHROME_PROFILE"
    exit 1
fi

echo "[*] 启动 Chrome..."
nohup "$CHROME_PATH" \
    --remote-debugging-port=9222 \
    --user-data-dir="$CHROME_PROFILE" \
    > /dev/null 2>&1 &

echo "[*] 等待初始化..."
sleep 8

if curl -s http://localhost:9222/json/version > /dev/null 2>&1; then
    echo "[+] Chrome 远程调试已就绪"
    echo "    $(curl -s http://localhost:9222/json/version | python3 -c 'import sys,json;print(json.load(sys.stdin).get("Browser",""))' 2>/dev/null)"
else
    echo "[!] 启动失败，请手动操作:"
    echo "    pkill -9 -f 'Google Chrome'"
    echo "    $CHROME_PATH --remote-debugging-port=9222 --user-data-dir='$CHROME_PROFILE'"
    exit 1
fi
