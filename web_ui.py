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

from config import Config, normalize_account_url, update_account_name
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
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC',sans-serif;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:#1a1a2e;min-height:100vh}
.header{background:rgba(255,255,255,.95);backdrop-filter:blur(10px);border-bottom:1px solid rgba(255,255,255,.2);padding:20px 32px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;box-shadow:0 2px 20px rgba(0,0,0,.08)}
.header h1{font-size:22px;font-weight:700;background:linear-gradient(135deg,#667eea,#764ba2);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.header .status{display:flex;align-items:center;gap:8px;font-size:13px;color:#555;background:#f0f0f5;padding:6px 14px;border-radius:20px}
.header .dot{width:8px;height:8px;border-radius:50%;background:#00b894;flex-shrink:0;box-shadow:0 0 6px rgba(0,184,148,.5)}
.header .dot.off{background:#d63031;box-shadow:0 0 6px rgba(214,48,49,.5)}
.container{max-width:960px;margin:0 auto;padding:32px 24px}
.card{background:#fff;border-radius:16px;border:none;padding:28px;margin-bottom:20px;box-shadow:0 4px 24px rgba(0,0,0,.08);transition:box-shadow .2s}
.card:hover{box-shadow:0 8px 32px rgba(0,0,0,.12)}
.card h2{font-size:16px;font-weight:700;margin-bottom:20px;display:flex;align-items:center;gap:8px;color:#1a1a2e}
.card h2 .badge{font-size:11px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;padding:2px 10px;border-radius:12px;font-weight:600}
.row{display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap}
.row>*{flex:1;min-width:120px}
label{display:block;font-size:12px;color:#888;margin-bottom:6px;font-weight:600;text-transform:uppercase;letter-spacing:.5px}
input,select{font-family:inherit;font-size:14px;padding:10px 14px;border:2px solid #e8e8ee;border-radius:10px;width:100%;outline:none;transition:all .2s;background:#fafafc}
input:focus,select:focus{border-color:#667eea;background:#fff;box-shadow:0 0 0 3px rgba(102,126,234,.12)}
button{font-family:inherit;font-size:14px;padding:10px 20px;border:none;border-radius:10px;cursor:pointer;font-weight:600;transition:all .2s;letter-spacing:.3px}
.btn-primary{background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;box-shadow:0 4px 12px rgba(102,126,234,.3)}
.btn-primary:hover{transform:translateY(-1px);box-shadow:0 6px 20px rgba(102,126,234,.4)}
.btn-primary:active{transform:translateY(0)}
.btn-danger{background:#fff;color:#d63031;border:2px solid #ffcccc}
.btn-danger:hover{background:#fff5f5;border-color:#d63031}
.btn-sm{padding:6px 14px;font-size:12px;border-radius:8px}
.btn-ghost{background:transparent;color:#888;padding:6px 12px}
.btn-ghost:hover{background:#f0f0f5;color:#555}
.btn-save{background:linear-gradient(135deg,#00b894,#00cec9);color:#fff;font-size:12px;padding:6px 16px;box-shadow:0 2px 8px rgba(0,184,148,.3)}
.btn-save:hover{transform:translateY(-1px)}
.btn-cancel{background:#f0f0f5;color:#888;font-size:12px;padding:6px 16px}
.btn-cancel:hover{background:#e0e0ea}
.account-item{display:flex;align-items:center;justify-content:space-between;padding:14px 0;border-bottom:1px solid #f2f2f8;transition:background .15s}
.account-item:hover{background:#fafafd;margin:0 -12px;padding-left:12px;padding-right:12px;border-radius:8px}
.account-item:last-child{border-bottom:none}
.account-info{flex:1;min-width:0}
.account-name{font-weight:600;font-size:14px;color:#1a1a2e;margin-bottom:2px}
.account-url{font-size:12px;color:#aaa;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:520px}
.account-actions{display:flex;gap:8px;align-items:center;flex-shrink:0}
.toggle{width:42px;height:24px;background:#ddd;border-radius:12px;cursor:pointer;position:relative;transition:all .25s;flex-shrink:0}
.toggle.on{background:#00b894}
.toggle::after{content:'';position:absolute;width:20px;height:20px;background:#fff;border-radius:50%;top:2px;left:2px;transition:all .25s;box-shadow:0 1px 3px rgba(0,0,0,.15)}
.toggle.on::after{left:20px}
.editing .account-info{flex:2}
.edit-input{font-size:13px;padding:6px 10px;border:2px solid #e0e0ea;border-radius:8px;width:100%;margin-bottom:6px;background:#fafafc;transition:all .2s}
.edit-input:focus{border-color:#667eea;box-shadow:0 0 0 3px rgba(102,126,234,.1)}
.disabled-tag{color:#ccc;font-size:11px;margin-left:6px}
.log-area{background:#1a1a2e;color:#c8d6e5;border-radius:12px;padding:20px;height:360px;overflow-y:auto;font-family:'SF Mono','Fira Code',Monaco,monospace;font-size:12px;line-height:1.8;white-space:pre-wrap;word-break:break-all}
.log-area .info{color:#74b9ff}
.log-area .success{color:#00b894}
.log-area .error{color:#ff7675}
.log-area .muted{color:#555}
.empty-state{text-align:center;padding:48px 24px;color:#ccc}
.empty-state .icon{font-size:40px;margin-bottom:12px}
.empty-state p{font-size:14px;margin-bottom:6px}
.empty-state .hint{font-size:12px;color:#ddd}
#runBtn:disabled{opacity:.6;cursor:not-allowed;transform:none}
.spinner{display:none;width:16px;height:16px;border:2.5px solid rgba(255,255,255,.3);border-top-color:#fff;border-radius:50%;animation:spin .6s linear infinite;margin-right:8px;vertical-align:middle}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.card{animation:fadeIn .3s ease-out}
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
      <div style="flex:5">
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
let editingUrl=null;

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
    el.innerHTML='<div class="empty-state"><div class="icon">📋</div><p>还没有对标账号</p><p class="hint">在上面输入抖音账号主页链接开始添加</p></div>';
    return;
  }
  el.innerHTML=accounts.map(a=>{
    const isEditing=a.url===editingUrl;
    if(isEditing){
      return '<div class="account-item editing">'+
        '<div class="account-info">'+
          '<input class="edit-input" id="editName" value="'+escAttr(a.name)+'" placeholder="账号名称">'+
          '<input class="edit-input" id="editUrl" value="'+escAttr(a.url)+'" placeholder="主页链接">'+
        '</div>'+
        '<div class="account-actions">'+
          '<button class="btn-save" onclick="saveEdit(\''+encodeURIComponent(a.url)+'\')">保存</button>'+
          '<button class="btn-cancel" onclick="cancelEdit()">取消</button>'+
        '</div>'+
      '</div>';
    }
    return '<div class="account-item">'+
      '<div class="account-info">'+
        '<div class="account-name">'+esc(a.name)+(a.enabled?'':'<span class="disabled-tag">(已停用)</span>')+'</div>'+
        '<div class="account-url">'+esc(a.url)+'</div>'+
      '</div>'+
      '<div class="account-actions">'+
        '<div class="toggle'+(a.enabled?' on':'')+'" onclick="toggleAccount(\''+encodeURIComponent(a.url)+'\')" title="启用/停用"></div>'+
        '<button class="btn-ghost btn-sm" onclick="startEdit(\''+encodeURIComponent(a.url)+'\')">编辑</button>'+
        '<button class="btn-danger btn-sm" onclick="deleteAccount(\''+encodeURIComponent(a.url)+'\')">删除</button>'+
      '</div>'+
    '</div>';
  }).join('');
}
function esc(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}
function escAttr(s){return s.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}

async function addAccount(){
  let url=document.getElementById('newUrl').value.trim();
  if(!url)return alert('请填写抖音主页链接');
  // 从"长按复制此条消息..."这类分享文案中自动提取链接
  const m=url.match(/https?:\/\/[^\s]+/);
  if(m)url=m[0];
  // 先通过 Chrome CDP 解析真实账号名称
  let name='';
  try{
    const rr=await fetch('/api/resolve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});
    const rd=await rr.json();
    if(rd.ok)name=rd.name;
  }catch(e){}
  if(!name)name='新账号';
  const r=await fetch('/api/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url,name})});
  if(!r.ok){const e=await r.json();alert(e.error||'添加失败');return}
  document.getElementById('newUrl').value='';
  await loadAccounts();
}
async function toggleAccount(urlEncoded){
  const url=decodeURIComponent(urlEncoded);
  const acc=accounts.find(a=>a.url===url);
  if(!acc)return;
  acc.enabled=!acc.enabled;
  await fetch('/api/accounts?url='+encodeURIComponent(url),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:acc.enabled})});
  renderAccounts();
}
async function deleteAccount(urlEncoded){
  const url=decodeURIComponent(urlEncoded);
  const acc=accounts.find(a=>a.url===url);
  if(!acc)return;
  if(!confirm('确定删除「'+acc.name+'」?'))return;
  await fetch('/api/accounts?url='+encodeURIComponent(url),{method:'DELETE'});
  await loadAccounts();
}

function startEdit(urlEncoded){
  editingUrl=decodeURIComponent(urlEncoded);
  renderAccounts();
}
function cancelEdit(){
  editingUrl=null;
  renderAccounts();
}
async function saveEdit(oldUrlEncoded){
  const oldUrl=decodeURIComponent(oldUrlEncoded);
  const newName=document.getElementById('editName').value.trim();
  const newUrl=document.getElementById('editUrl').value.trim();
  if(!newName||!newUrl)return alert('名称和链接不能为空');
  if(newUrl!==oldUrl&&accounts.some(a=>a.url===newUrl))return alert('该主页链接已存在');
  const r=await fetch('/api/accounts?url='+encodeURIComponent(oldUrl),{
    method:'PUT',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:newName,url:newUrl})
  });
  if(!r.ok){const e=await r.json();alert(e.error||'更新失败');return}
  editingUrl=null;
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
            url = body.get("url", "").strip()
            # 从分享文案中提取链接（如"长按复制此条消息... https://v.douyin.com/xxx/"）
            match = re.search(r"https?://\S+", url)
            if match:
                url = match.group(0)
            if not url:
                return self._send_json({"error": "主页链接必填"}, 400)
            name = body.get("name", "").strip()
            if not name:
                # 用链接生成临时占位名，后期抓取时会自动更新为真实昵称
                name = "新账号"
            data = _load_accounts()
            dy = data.setdefault("douyin", [])
            # 检查重复 URL
            normalized_new = normalize_account_url(url)
            for existing in dy:
                if normalize_account_url(existing.get("url", "")) == normalized_new:
                    return self._send_json({"error": f"该主页链接已存在: {existing.get('name', '')}"}, 409)
            dy.append({"name": name, "url": url, "enabled": True})
            _save_accounts(data)
            return self._send_json({"ok": True})

        # API: 更新/删除账号（通过 URL 定位）
        if method in ("PUT", "DELETE") and path == "/api/accounts":
            target_url = qs.get("url", [""])[0]
            if not target_url:
                return self._send_json({"error": "url query parameter required"}, 400)
            data = _load_accounts()
            dy = data.get("douyin", [])
            found_idx = None
            for i, item in enumerate(dy):
                if normalize_account_url(item.get("url", "")) == normalize_account_url(target_url):
                    found_idx = i
                    break
            if found_idx is None:
                return self._send_json({"error": "account not found"}, 404)
            if method == "PUT":
                body = self._read_body()
                for k in ("name", "url", "enabled"):
                    if k in body:
                        # URL 变更时检查冲突
                        if k == "url" and normalize_account_url(body["url"]) != normalize_account_url(target_url):
                            for j, item in enumerate(dy):
                                if j != found_idx and normalize_account_url(item.get("url", "")) == normalize_account_url(body["url"]):
                                    return self._send_json({"error": f"该主页链接已被 {item.get('name', '')} 使用"}, 409)
                        dy[found_idx][k] = body[k]
                _save_accounts(data)
                return self._send_json({"ok": True})
            if method == "DELETE":
                dy.pop(found_idx)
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

        # API: 解析链接 → 获取真实昵称
        if method == "POST" and path == "/api/resolve":
            body = self._read_body()
            url = body.get("url", "").strip()
            if not url:
                return self._send_json({"error": "url required"}, 400)
            # 提取纯链接
            match = re.search(r"https?://\S+", url)
            if match:
                url = match.group(0)
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    browser = p.chromium.connect_over_cdp("http://localhost:9222")
                    # 新建一个标签页操作，不影响用户当前页面
                    page = browser.contexts[0].new_page()
                    captured = []
                    def on_response(response):
                        if "user/profile/other" in response.url:
                            captured.append(response.json())
                    page.on("response", on_response)
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=15000)
                        page.wait_for_timeout(3000)
                    except Exception:
                        pass
                    page.remove_listener("response", on_response)
                    page.close()
                    nickname = ""
                    for fut in captured:
                        try:
                            body = fut
                            user = body.get("user", {})
                            nickname = user.get("nickname", "") or user.get("unique_id", "") or user.get("short_id", "")
                            if nickname:
                                break
                        except Exception:
                            continue
                    if nickname:
                        return self._send_json({"ok": True, "name": nickname})
                    return self._send_json({"ok": False, "error": "未能解析出账号名称"})
            except Exception as e:
                return self._send_json({"ok": False, "error": f"Chrome 连接失败: {e}"})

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
        dy_accounts = config.enabled_accounts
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
                        if posts:
                            actual_name = posts[0].get("author_name", "")
                            if actual_name and actual_name != account.name:
                                LOG_QUEUE.put(("info", f"  昵称已更新: {account.name} -> {actual_name}"))
                                update_account_name(account.url, actual_name)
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
