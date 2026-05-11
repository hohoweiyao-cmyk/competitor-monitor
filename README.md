# 对标账号数据监控

自动拉取抖音和小红书对标账号的最新内容，写入飞书多维表格，方便运营团队追踪竞品动态。

## 功能

- **多平台支持**：抖音、小红书
- **CDP 免接口**：通过 Chrome 远程调试获取数据，无需调用官方 API
- **登录态复用**：Chrome Profile 持久化，一次登录长期有效
- **飞书输出**：自动写入飞书多维表格，支持去重和增量更新
- **Web 管理界面**：可视化添加/管理对标账号，一键拉取
- **命令行模式**：适合定时任务 (crontab)

## 快速开始

### 1. 安装

```bash
git clone <your-repo-url>
cd competitor-monitor
bash setup.sh
```

### 2. 配置飞书

编辑 `.env`，填入飞书应用配置：

```
FEISHU_APP_ID=cli_xxxxxxxx
FEISHU_APP_SECRET=xxxxxxxx
FEISHU_APP_TOKEN=bascnxxxxxxxx
FEISHU_TABLE_ID=tblxxxxxxxx
```

**获取方式**：
1. 打开 [飞书开放平台](https://open.feishu.cn/)，创建企业自建应用
2. 获取 App ID 和 App Secret
3. 在飞书多维表格中新建表格，URL 中的 `/base/XXX?table=YYY` 分别对应 APP_TOKEN 和 TABLE_ID
4. 将应用添加到多维表格的协作者中

### 3. 添加对标账号

编辑 `accounts.json`，格式如下：

```json
{
  "douyin": [
    {
      "name": "账号备注名",
      "url": "https://www.douyin.com/user/MS4wLjABAAAA...",
      "enabled": true
    }
  ],
  "xiaohongshu": [
    {
      "name": "账号备注名",
      "url": "https://www.xiaohongshu.com/user/profile/xxx",
      "enabled": false
    }
  ]
}
```

抖音主页链接从浏览器地址栏复制，格式为 `https://www.douyin.com/user/xxxx`。

### 4. 登录平台

首次使用需要在 Chrome 中登录抖音/小红书：

```bash
bash start_chrome.sh
```

在打开的 Chrome 窗口中手动登录抖音和小红书，登录状态会自动保存。

### 5. 拉取数据

```bash
bash run.sh           # 命令行拉取
python3 web_ui.py     # 或启动 Web 管理界面 http://localhost:8080
```

## 定时任务

每天自动拉取一次：

```bash
crontab -e
```

添加：

```
0 9 * * * cd /path/to/competitor-monitor && bash run.sh >> /tmp/monitor.log 2>&1
```

## 文件结构

```
competitor-monitor/
├── main.py              # CLI 入口
├── web_ui.py            # Web 管理界面 (纯标准库，零依赖)
├── config.py            # 配置加载
├── accounts.json        # 对标账号列表
├── scrapers/
│   ├── douyin.py        # 抖音采集器
│   └── xiaohongshu.py   # 小红书采集器
├── writers/
│   └── feishu.py        # 飞书多维表格写入
└── data/
    └── chrome-profile/  # Chrome 持久化登录态
```

## 注意事项

- 首次启动 Chrome 后会进入一个全新的浏览器窗口，需要手动安装需要的浏览器插件并从旧 Chrome 中迁移书签等数据
- 飞书 API 有频率限制，大批量数据会自动分批写入
- 账号之间自动间隔 3 秒，避免触发平台风控

## 依赖

- Python 3.9+
- Google Chrome
- Playwright (Python)
