"""对标账号数据监控 — Web 管理页面 (纯标准库，零依赖)"""

import json
import sys
import os
import re
import queue
import threading
import asyncio
from datetime import datetime
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))

from config import Config
from scrapers.douyin import DouyinScraper

LOG_QUEUE: queue.Queue = queue.Queue()
_log_buffer: list[dict] = []
scrape_running = False

# ── HTML ──────────────────────────────────────────────────

PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>对标账号监控</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f5f6fa;color:#2d3436;min-height:100vh}
.header{background:#fff;border-bottom:1px solid #e1e4e8;padding:16px 24px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
.header h1{font-size:20px;font-weight:600}
.header .status{display:flex;align-items:center;gap:8px;font-size:13px;color:#636e72}
.header .dot{width:8px;height:8px;border-radius:50%;background:#00b894;flex-shrink:0}
.header .dot.off{background:#d63031}
.container{max-width:900px;margin:0 auto;padding:24px}
.card{background:#fff;border-radius:8px;border:1px solid #e1e4e8;padding:20px;margin-bottom:16px}
.card h2{font-size:15px;font-weight:600;margin-bottom:16px;display:flex;align-items:center;gap:8px}
.card h2 .badge{font-size:11px;background:#dfe6e9;color:#636e72;padding:2px 8px;border-radius:10px}
.row{display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap}
.row>*{flex:1;min-width:120px}
label{display:block;font-size:12px;color:#636e72;margin-bottom:4px;font-weight:500}
input,select,button{font-family:inherit;font-size:14px}
input,select{padding:8px 12px;border:1px solid #dfe6e9;border-radius:6px;width:100%;outline:none;transition:border .2s}
input:focus,select:focus{border-color:#0984e3}
button{padding:8px 16px;border:none;border-radius:6px;cursor:pointer;font-weight:500;transition:all .15s}
.btn-primary{background:#0984e3;color:#fff}
.btn-primary:hover{background:#0773c5}
.btn-danger{background:#fff;color:#d63031;border:1px solid #d63031}
.btn-danger:hover{background:#d63031;color:#fff}
.btn-sm{padding:4px 12px;font-size:12px}
.account-item{display:flex;align-items:center;justify-content:space-between;padding:10px 0;border-bottom:1px solid #f1f2f6}
.account-item:last-child{border-bottom:none}
.account-info{flex:1;min-width:0}
.account-name{font-weight:500;font-size:14px}
.account-url{font-size:12px;color:#636e72;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:500px}
.account-actions{display:flex;gap:8px;align-items:center}
.toggle{width:40px;height:22px;background:#dfe6e9;border-radius:11px;cursor:pointer;position:relative;transition:background .2s;flex-shrink:0}
.toggle.on{background:#00b894}
.toggle::after{content:'';position:absolute;width:18px;height:18px;background:#fff;border-radius:50%;top:2px;left:2px;transition:left .2s}
.toggle.on::after{left:20px}
.log-area{background:#2d3436;color:#dfe6e9;border-radius:6px;padding:16px;height:350px;overflow-y:auto;font-family:'SF Mono',Monaco,monospace;font-size:12px;line-height:1.6;white-space:pre-wrap;word-break:break-all}
.log-area .info{color:#74b9ff}
.log-area .success{color:#00b894}
.log-area .error{color:#d63031}
.log-area .muted{color:#636e72}
.empty-state{text-align:center;padding:40px 20px;color:#b2bec3}
.empty-state p{font-size:14px;margin-bottom:8px}
#runBtn:disabled{opacity:.6;cursor:not-allowed}
.spinner{display:none;width:14px;height:14px;border:2px solid #fff;border-top-color:transparent;border-radius:50%;animation:spin .6s linear infinite;margin-right:6px;vertical-align:middle}
@keyframes spin{to{transform:rotate(360deg)}}
</style>
</head>
<body>

<div class="header">
  <h1>对标账号数据监控</h1>
  <div class="status">
    <span class="dot" id="statusDot"></span>
    <span id="statusText">检查中...</span>
  </div>
</div>

<div class="container">

  <div class="card">
    <h2>拉取设置</h2>
    <div class="row">
      <div>
        <label>拉取最近 (天)</label>
        <input type="number" id="fetchDays" value="7" min="1" max="365">
      </div>
      <div>
        <label>每个账号最多 (条)</label>
        <input type="number" id="maxPosts" value="30" min="1" max="500">
      </div>
      <div style="flex:0">
        <label>&nbsp;</label>
        <button class="btn-primary btn-sm" onclick="saveConfig()">保存</button>
      </div>
    </div>
  </div>

  <div class="card">
    <h2>对标账号 <span class="badge" id="accountCount">0</span></h2>
    <div class="row" style="margin-bottom:16px">
      <div style="flex:2">
        <label>账号名称</label>
        <input type="text" id="newName" placeholder="例: 人民日报">
      </div>
      <div style="flex:4">
        <label>抖音主页链接</label>
        <input type="text" id="newUrl" placeholder="https://www.douyin.com/user/MS4wLjABAAAA...">
      </div>
      <div style="flex:0">
        <label>&nbsp;</label>
        <button class="btn-primary" onclick="addAccount()">添加</button>
      </div>
    </div>
    <div id="accountList"></div>
  </div>

  <div class="card">
    <h2>数据拉取</h2>
    <div style="display:flex;gap:12px;align-items:center;margin-bottom:12px;flex-wrap:wrap">
      <button class="btn-primary" id="runBtn" onclick="runScrape()">
        <span class="spinner" id="spinner"></span>开始拉取
      </button>
      <span style="font-size:12px;color:#636e72" id="lastRun"></span>
    </div>
    <div class="log-area" id="logArea"><span class="muted">等待运行...</span></div>
  </div>

</div>

<script>
let accounts=[];
let logPolling=null;

async function init(){
  await Promise.all([loadAccounts(),loadConfig(),checkStatus()]);
  setInterval(checkStatus,10000);
}
init();

async function loadAccounts(){
  const r=await fetch('/api/accounts');
  accounts=await r.json();
  renderAccounts();
}
function renderAccounts(){
  document.getElementById('accountCount').textContent=accounts.length;
  const el=document.getElementById('accountList');
  if(!accounts.length){
    el.innerHTML='<div class="empty-state"><p>还没有对标账号</p><p style="font-size:12px">在上面输入抖音账号主页链接开始添加</p></div>';
    return;
  }
  el.innerHTML=accounts.map((a,i)=>'<div class="account-item">'+
    '<div class="account-info">'+
      '<div class="account-name">'+esc(a.name)+(a.enabled?'':' <span style="color:#b2bec3;font-size:11px">(已停用)</span>')+'</div>'+
      '<div class="account-url">'+esc(a.url)+'</div>'+
    '</div>'+
    '<div class="account-actions">'+
      '<div class="toggle'+(a.enabled?' on':'')+'" onclick="toggleAccount('+i+')" title="启用/停用"></div>'+
      '<button class="btn-danger btn-sm" onclick="deleteAccount('+i+')">删除</button>'+
    '</div>'+
  '</div>').join('');
}
function esc(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}

async function addAccount(){
  const name=document.getElementById('newName').value.trim();
  const url=document.getElementById('newUrl').value.trim();
  if(!name||!url)return alert('请填写账号名称和主页链接');
  await fetch('/api/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,url})});
  document.getElementById('newName').value='';
  document.getElementById('newUrl').value='';
  await loadAccounts();
}
async function toggleAccount(i){
  accounts[i].enabled=!accounts[i].enabled;
  await fetch('/api/accounts/'+i,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(accounts[i])});
  renderAccounts();
}
async function deleteAccount(i){
  if(!confirm('确定删除「'+accounts[i].name+'」?'))return;
  await fetch('/api/accounts/'+i,{method:'DELETE'});
  await loadAccounts();
}

async function loadConfig(){
  const r=await fetch('/api/config');
  const c=await r.json();
  document.getElementById('fetchDays').value=c.fetch_days;
  document.getElementById('maxPosts').value=c.max_posts_per_account;
}
async function saveConfig(){
  await fetch('/api/config',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({
    fetch_days:parseInt(document.getElementById('fetchDays').value),
    max_posts_per_account:parseInt(document.getElementById('maxPosts').value)
  })});
  addLog('success','设置已保存');
}

async function runScrape(){
  const btn=document.getElementById('runBtn');
  btn.disabled=true;
  document.getElementById('spinner').style.display='inline-block';
  document.getElementById('logArea').innerHTML='';
  try{
    const r=await fetch('/api/run',{method:'POST'});
    const data=await r.json();
    if(data.ok) startLogPolling();
    else{addLog('error',data.error||'启动失败');btn.disabled=false;document.getElementById('spinner').style.display='none';}
  }catch(e){
    addLog('error','请求失败: '+e.message);
    btn.disabled=false;
    document.getElementById('spinner').style.display='none';
  }
}
function startLogPolling(){
  if(logPolling)clearInterval(logPolling);
  let cursor=0;
  logPolling=setInterval(async()=>{
    try{
      const r=await fetch('/api/logs?cursor='+cursor);
      const data=await r.json();
      for(const line of data.lines)addLog(line.type,line.text);
      cursor=data.cursor;
      if(data.done){
        clearInterval(logPolling);logPolling=null;
        document.getElementById('runBtn').disabled=false;
        document.getElementById('spinner').style.display='none';
        document.getElementById('lastRun').textContent='上次运行: '+new Date().toLocaleString();
      }
    }catch(e){}
  },500);
}
function addLog(type,text){
  const el=document.getElementById('logArea');
  const cls=type==='error'?'error':type==='success'?'success':'info';
  el.innerHTML+='<span class="'+cls+'">'+esc(text)+'</span>\n';
  el.scrollTop=el.scrollHeight;
}

async function checkStatus(){
  try{
    const r=await fetch('/api/status');
    const s=await r.json();
    const dot=document.getElementById('statusDot');
    const text=document.getElementById('statusText');
    if(s.chrome&&s.douyin){dot.className='dot';text.textContent='已连接 · 抖音已登录';}
    else if(s.chrome){dot.className='dot off';text.textContent='Chrome已连接 · 抖音未登录';}
    else{dot.className='dot off';text.textContent='Chrome未连接';}
  }catch(e){
    document.getElementById('statusDot').className='dot off';
    document.getElementById('statusText').textContent='服务异常';
  }
}
</script>
</body>
</html>"""


# ── 数据操作 ──

def _load_accounts():
    accounts_file = BASE_DIR / "accounts.json"
    example_file = BASE_DIR / "accounts.example.json"
    if not accounts_file.exists() and example_file.exists():
        import shutil
        shutil.copy(example_file, accounts_file)
    if accounts_file.exists():
        return json.loads(accounts_file.read_text())
    return {"douyin": [], "xiaohongshu": []}

def _save_accounts(data):
    (BASE_DIR / "accounts.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))


# ── HTTP Handler ──

class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass  # 关闭访问日志

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length:
            return json.loads(self.rfile.read(length))
        return {}

    def _route(self, method, path):
        # 解析路径
        parsed = urlparse(path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        # 静态页面
        if method == "GET" and path == "/":
            html = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        # API: 账号列表
        if method == "GET" and path == "/api/accounts":
            data = _load_accounts()
            result = []
            for item in data.get("douyin", []):
                result.append({
                    "name": item.get("name", ""),
                    "url": item.get("url", ""),
                    "enabled": item.get("enabled", True),
                })
            return self._send_json(result)

        # API: 添加账号
        if method == "POST" and path == "/api/accounts":
            body = self._read_body()
            name = body.get("name", "").strip()
            url = body.get("url", "").strip()
            if not name or not url:
                return self._send_json({"error": "name and url required"}, 400)
            data = _load_accounts()
            data.setdefault("douyin", []).append({"name": name, "url": url, "enabled": True})
            _save_accounts(data)
            return self._send_json({"ok": True})

        # API: 更新/删除账号
        m = re.match(r"/api/accounts/(\d+)", path)
        if m:
            idx = int(m.group(1))
            data = _load_accounts()
            dy = data.get("douyin", [])
            if idx < 0 or idx >= len(dy):
                return self._send_json({"error": "index out of range"}, 400)
            if method == "PUT":
                body = self._read_body()
                for k in ("name", "url", "enabled"):
                    if k in body:
                        dy[idx][k] = body[k]
                _save_accounts(data)
                return self._send_json({"ok": True})
            if method == "DELETE":
                dy.pop(idx)
                _save_accounts(data)
                return self._send_json({"ok": True})

        # API: 配置
        if method == "GET" and path == "/api/config":
            return self._send_json({
                "fetch_days": int(os.getenv("FETCH_DAYS", "7")),
                "max_posts_per_account": int(os.getenv("MAX_POSTS_PER_ACCOUNT", "30")),
            })
        if method == "PUT" and path == "/api/config":
            body = self._read_body()
            if "fetch_days" in body:
                os.environ["FETCH_DAYS"] = str(body["fetch_days"])
            if "max_posts_per_account" in body:
                os.environ["MAX_POSTS_PER_ACCOUNT"] = str(body["max_posts_per_account"])
            return self._send_json({"ok": True})

        # API: 运行
        if method == "POST" and path == "/api/run":
            global scrape_running
            if scrape_running:
                return self._send_json({"ok": False, "error": "正在运行中，请等待完成"})
            scrape_running = True
            threading.Thread(target=_run_scrape, daemon=True).start()
            return self._send_json({"ok": True})

        # API: 日志
        if method == "GET" and path == "/api/logs":
            global _log_buffer
            _drain_logs()
            cursor = int(qs.get("cursor", ["0"])[0])
            new_lines = _log_buffer[cursor:]
            done = any(l["type"] == "__DONE__" for l in new_lines)
            new_lines = [l for l in new_lines if l["type"] != "__DONE__"]
            return self._send_json({
                "lines": new_lines,
                "cursor": len(_log_buffer),
                "done": done,
            })

        # API: 状态
        if method == "GET" and path == "/api/status":
            chrome_ok = False
            douyin_ok = False
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    browser = p.chromium.connect_over_cdp("http://localhost:9222")
                    chrome_ok = True
                    cookies = browser.contexts[0].cookies()
                    douyin_ok = any("odin_tt" in c.get("name", "") for c in cookies)
                    browser.close()
            except Exception:
                pass
            return self._send_json({"chrome": chrome_ok, "douyin": douyin_ok})

        # 404
        return self._send_json({"error": "not found"}, 404)

    do_GET = lambda self: self._route("GET", self.path)
    do_POST = lambda self: self._route("POST", self.path)
    do_PUT = lambda self: self._route("PUT", self.path)
    do_DELETE = lambda self: self._route("DELETE", self.path)


def _drain_logs():
    while True:
        try:
            item = LOG_QUEUE.get_nowait()
            _log_buffer.append({"type": item[0], "text": item[1]})
        except queue.Empty:
            break


def _run_scrape():
    global scrape_running
    try:
        LOG_QUEUE.put(("info", "开始拉取..."))
        config = Config.load()
        dy_accounts = config.accounts
        if not dy_accounts:
            LOG_QUEUE.put(("error", "没有启用的对标账号，请先添加"))
            return

        LOG_QUEUE.put(("info", f"共 {len(dy_accounts)} 个对标账号，拉取最近 {config.fetch_days} 天"))

        async def do_scrape():
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.connect_over_cdp(config.chrome_cdp_url)
                context = browser.contexts[0] if browser.contexts else await browser.new_context()
                page = await context.new_page()
                all_posts = []
                for i, account in enumerate(dy_accounts, 1):
                    LOG_QUEUE.put(("info", f"[{i}/{len(dy_accounts)}] {account.name}"))
                    scraper = DouyinScraper(page, config)
                    try:
                        posts = await scraper.scrape(account)
                        LOG_QUEUE.put(("success", f"  -> {len(posts)} 条内容"))
                        all_posts.extend(posts)
                    except Exception as e:
                        LOG_QUEUE.put(("error", f"  -> 失败: {e}"))
                await page.close()
                if all_posts:
                    LOG_QUEUE.put(("info", f"共获取 {len(all_posts)} 条内容，写入飞书..."))
                    from writers.feishu import FeishuWriter
                    writer = FeishuWriter(config)
                    writer.write(all_posts)
                    LOG_QUEUE.put(("success", "写入完成!"))
                else:
                    LOG_QUEUE.put(("info", "没有获取到新内容"))

        asyncio.run(do_scrape())
    except Exception as e:
        LOG_QUEUE.put(("error", f"运行失败: {e}"))
    finally:
        scrape_running = False
        LOG_QUEUE.put(("info", f"完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"))
        LOG_QUEUE.put(("__DONE__", ""))


def main():
    port = int(os.getenv("WEB_PORT", "8080"))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print("=" * 48)
    print("  对标账号数据监控 — Web 管理页面")
    print(f"  打开浏览器: http://localhost:{port}")
    print("=" * 48)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] 已停止")


if __name__ == "__main__":
    main()
