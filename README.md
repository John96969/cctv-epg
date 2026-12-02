# 央视 / 卫视 EPG

一个零依赖、可静态部署的 IPTV 节目单项目：自动抓取公开 EPG 源，经过频道别名匹配、节目合并去重和描述补全，输出标准 XMLTV 与一个可直接打开的仪表盘。

当前覆盖 **62 个频道**（央视 20 个 + 卫视 42 个），默认输出 **8 天窗口**（昨天 + 今天 + 未来 6 天）。

## 快速开始

要求：Python 3.10+，不需要安装任何第三方库。

```powershell
cd <你的项目目录>
python epg\build.py
```

首次运行会下载三个源（约 9MB），大约 60–90 秒。完成后：

- 直接双击 `index.html` 查看仪表盘（数据已内嵌在 `data/data.js`，不依赖本地服务器）。
- XMLTV 在 `data/epg.xml.gz` 和 `data/epg.xml`。
- 也可以双击 `run.bat` 一键构建。

构建后建议跑一次校验：

```powershell
python epg\validate.py
```

如果所在网络访问 `51zmt` 需要代理，脚本会自动读取 Windows 系统代理；也可以显式指定：

```powershell
python epg\build.py --proxy http://127.0.0.1:10808
```

关闭代理自动探测：

```powershell
python epg\build.py --proxy ""
```

## 目录结构

```
直播源/
├─ config/
│  ├─ channels.json      # 频道注册表：id、标准名、分组、别名
│  └─ sources.json       # 数据源、优先级、时间窗、代理设置
├─ epg/
│  ├─ build.py           # 主流程：采集 → 匹配 → 合并 → 导出
│  ├─ fetch.py           # 下载、gzip 解压、代理
│  ├─ parse.py           # XMLTV 解析与频道别名匹配
│  ├─ merge.py           # 多源节目合并、去重、描述补全
│  ├─ common.py          # 时间、名称标准化、描述质量判断
│  └─ validate.py        # 产物校验：频道引用、重复、重叠、覆盖率
├─ data/                 # 构建产物（不建议提交到 Git）
├─ assets/               # 仪表盘样式与脚本
├─ index.html            # 仪表盘入口
└─ .github/workflows/build.yml
```

## 输出文件

| 文件 | 说明 |
|---|---|
| `data/epg.xml.gz` | 推荐订阅的 XMLTV，GZip 压缩 |
| `data/epg.xml` | 明文 XMLTV，便于调试 |
| `data/stats.json` | 总计、分组、逐频道统计 |
| `data/status.json` | 每个源的成功状态、最近成功时间、耗时 |
| `data/unmatched.json` | 没有匹配到频道注册表的源频道，用来补别名 |
| `data/data.js` | 仪表盘内嵌数据，`window.EPG_DATA` |

## 三个数据源怎么配合

- **51zmt（优先级 1）**：老张的 EPG `e1.xml.gz`，央视/卫视约 2 天，每天早晨更新。负责“近期时间表以谁为准”。
- **laobai（优先级 2）**：老白 EPG `https://laobaiepg.laobaitv.net/guide.xml.gz`，约 8 天窗口，北京时间 01:00 / 09:00 / 17:00 更新。负责“把节目表拉长到一周”，央视覆盖较完整，部分卫视只到 2–3 天；央视/卫视条目基本不带描述，描述仍靠 sggc 补。
- **sggc（优先级 3）**：公开 XMLTV（来源 `github.com/sggc/SD-EPG`），约 9 天窗口、描述较全。负责“补描述、补缝隙”。

合并规则：

1. 高优先级源先落表；低优先级源只补没有节目覆盖的时间段。
2. 同一频道、同一开始时间（±2 分钟）视为同一档节目，允许标题中英文不同，用低优先级源的描述补全。
3. 描述过滤“暂无节目描述”“无描述”等占位文案，也过滤与标题完全相同的伪描述。
4. 合并后做重叠裁剪和同期去重，保证同一频道不会出现时间重叠。

## 配置频道

编辑 `config/channels.json`：

```json
{
  "id": "CCTV5",
  "name": "CCTV5",
  "group": "央视",
  "aliases": ["CCTV-5", "CCTV5体育", "CCTV-5体育", "央视体育"]
}
```

- `id` 是最终 XMLTV 的 `channel id`，建议与播放器 M3U 里的 `tvg-id` 保持一致。
- `aliases` 越全，越不容易漏频道。名称匹配会自动处理空格、连字符、全半角，以及“高清 / 超清 / 标清 / 4K”后缀。
- 新频道加完后运行一次，查看 `data/unmatched.json` 里是否有本该匹配上的源频道名。

## 调整时间窗

`config/sources.json`：

```json
"settings": {
  "days_back": 1,
  "days_forward": 6,
  "desc_min_length": 8,
  "proxy": "auto"
}
```

也可以临时覆盖：

```powershell
python epg\build.py --days-back 0 --days-forward 3
```

## 部署到 GitHub Pages

1. 新建仓库，把本项目推上去（`data/` 已被 `.gitignore` 忽略，不需要提交生成物）。
2. 仓库 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
3. 每次 push 到 `main`、手动运行 `Build EPG` 工作流，或等定时任务（北京时间 07:20、19:20）。
4. 工作流会把 `index.html`、`assets/`、`data/` 打包发布，不会往仓库提交数据。

XMLTV 订阅地址就是：

```
https://<你的用户名>.github.io/<仓库名>/data/epg.xml.gz
```

## 常见问题

**为什么有的频道只有 2–3 天节目？**
51zmt 本身只提供约 2 天，sggc 补到第 3 天；laobai 对央视基本能给到 7 天，但部分卫视在源里只有 2–3 天。仪表盘里每个频道都标了实际“时间范围”，不会假装有数据。想补齐更多卫视，可以再加长窗口源，或在 `sources.json` 里调整源优先级。

**某个频道没有数据？**
先看 `data/unmatched.json` 中该源的频道名，把对应名称加进 `channels.json` 的 `aliases`。如果是源本身没有这个频道，可以在 `sources.json` 里换源或关闭该源。

**定时任务没有按点运行？**
GitHub Actions 的 `schedule` 不保证准时：可能延迟几分钟，负载高时也可能被丢弃。先确认工作流在默认分支 `main` 且状态为 active；如果连续错过，向 `main` 推一次提交重新同步调度，或在 Actions 页面手动运行 `Build EPG`。

**描述覆盖率不高？**
目前 54.2% 的主要原因是未来几天只有 laobai 的时间表、没有描述；近 3 天有 sggc 补描述，覆盖率明显更高。把更多带描述的公开 XMLTV 加为低优先级源即可，合并逻辑会自动按时段补描述。也可以后续接 TMDB/人工描述库。

**数据源的版权？**
51zmt 首页明确写明“仅供个人使用，请勿商用”；laobai 为公开 EPG 站（仓库 `zqs1qiwan/laobaiepg`）；sggc 为公开 GitHub 数据。请保留来源说明，不要将本项目用于商业分发。本项目只处理节目单，不包含任何直播流。

## 后续可加的能力

- 增加更多源（地方台、港台、国际台），按 `priority` 排队。
- 生成频道 Logo、节目标签、每周统计。
- 把描述库拆到 SQLite，支持人工校对。
- 增加“当前正在播”页面和订阅提醒。
