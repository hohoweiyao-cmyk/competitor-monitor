#!/bin/bash
# 对标账号数据监控 — 一键安装脚本
# 使用方法: bash setup.sh
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info()  { echo -e "${GREEN}[+]${NC} $1"; }
warn()  { echo -e "${YELLOW}[*]${NC} $1"; }
error() { echo -e "${RED}[!]${NC} $1"; }

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "================================================"
echo "  对标账号数据监控 — 安装向导"
echo "================================================"
echo ""

# ── 1. 检查 Python ──────────────────────────────────────

info "检查 Python 环境..."
PYTHON=""
for cmd in python3 python; do
    if command -v $cmd &>/dev/null; then
        VER=$($cmd -c 'import sys; print(sys.version_info[:2])' 2>/dev/null || true)
        MAJOR=$(echo "$VER" | grep -o '[0-9]\+' | head -1)
        if [ "$MAJOR" -ge 3 ] 2>/dev/null; then
            PYTHON=$cmd
            info "找到 $($PYTHON --version 2>&1)"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    error "未找到 Python 3，请先安装: https://www.python.org/downloads/"
    exit 1
fi

# ── 2. 安装 Python 依赖 ─────────────────────────────────

info "安装 Python 依赖..."
$PYTHON -m pip install --user -r requirements.txt --quiet 2>&1 | tail -1

# ── 3. 检查 Chrome ──────────────────────────────────────

info "检查 Chrome 浏览器..."
CHROME_PATH=""
for candidate in \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    "/Applications/Google Chrome regular.app/Contents/MacOS/Google Chrome" \
    "/Applications/Chromium.app/Contents/MacOS/Chromium" \
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"; do
    if [ -f "$candidate" ]; then
        CHROME_PATH="$candidate"
        info "找到 $(basename "$(dirname "$(dirname "$(dirname "$candidate")")")")"
        break
    fi
done

if [ -z "$CHROME_PATH" ]; then
    warn "未找到 Chrome，请手动安装 Google Chrome"
    warn "下载地址: https://www.google.com/chrome/"
fi

# ── 4. 配置文件 ──────────────────────────────────────────

if [ ! -f .env ]; then
    cp .env.example .env
    warn "已创建 .env 文件，请编辑填入飞书应用配置"
    warn "获取方式见 README.md"
else
    info ".env 已存在，跳过"
fi

if [ ! -f accounts.json ]; then
    if [ -f accounts.example.json ]; then
        cp accounts.example.json accounts.json
        info "已创建 accounts.json，请编辑填入你要监控的对标账号"
    fi
else
    info "accounts.json 已存在，跳过"
fi

# ── 5. Chrome Profile ───────────────────────────────────

PROFILE_DIR="$SCRIPT_DIR/data/chrome-profile"
if [ ! -d "$PROFILE_DIR" ]; then
    warn "即将创建 Chrome 持久化 Profile 目录"
    warn "首次启动 Chrome 后，你需要在浏览器中登录抖音和小红书"
    warn "登录状态会保存在这个 Profile 中，下次无需重复登录"
    mkdir -p "$PROFILE_DIR"
    info "Chrome Profile 目录已创建: $PROFILE_DIR"
fi

# ── 6. 启动 Chrome 远程调试 ─────────────────────────────

if curl -s http://localhost:9222/json/version >/dev/null 2>&1; then
    info "Chrome 远程调试已在运行 (端口 9222)"
else
    if [ -n "$CHROME_PATH" ]; then
        warn "正在启动 Chrome 远程调试..."
        warn "请在打开的 Chrome 窗口中登录抖音和小红书，然后关闭窗口即可"
        "$CHROME_PATH" \
            --remote-debugging-port=9222 \
            --user-data-dir="$PROFILE_DIR" &
        sleep 5
        if curl -s http://localhost:9222/json/version >/dev/null 2>&1; then
            info "Chrome 远程调试已启动"
        else
            warn "Chrome 启动中，请稍后手动运行: bash start_chrome.sh"
        fi
    fi
fi

# ── 完成 ─────────────────────────────────────────────────

echo ""
echo "================================================"
echo "  安装完成！"
echo "================================================"
echo ""
echo "  接下来的步骤:"
echo "  1. 编辑 .env          — 填入飞书应用配置"
echo "  2. 编辑 accounts.json — 添加对标账号"
echo "  3. 在 Chrome 中登录抖音和小红书"
echo ""
echo "  启动方式:"
echo "    bash run.sh                # 命令行批量拉取"
echo "    python3 web_ui.py          # Web 管理界面 (http://localhost:8080)"
echo ""
