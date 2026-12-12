# 一起公会 · 站点

> **状态**：**已结项 · 自动运行中**（2026-11-26 结项，代码冻结于 tag `v1.0-final`）
> **处置**：保留，不需要日常维护 —— 数据由 GitHub Actions 每日/每周抓取并提交，Netlify 自动构建；
> 唯一的"值班"是收到 Actions 失败通知时看一眼（入口见文末「自动运行」）。故障定位先读 `AGENTS.md`「自检」与「验证边界」。
> **出处**：2025-03 起自建；远程仓库 <https://github.com/xinming-chenniang/yiqi>（PUBLIC，Actions 分钟数不限）
> **关联**：`D:\开发项目\AGENTS.md` 项目清单；结项记录 `D:\开发项目\handoffs\archive\（已完成）20261126-yiqi-结项保活.md`

魔兽世界「一起」公会的静态站点：首页统计、职业天梯、开荒记录、公会画廊，以及「其他」里的归档攻略与视频。

- 前端：原生 ES Modules + 多文件 CSS，无构建步骤
- 后端：Netlify Functions（WCL 代理、Cloudinary 图床）
- 数据：Raider.IO / Wowhead 公开接口离线抓取 → 生成 `data/page_data.json` 与 `js/data/*-tier-list.js`

详细设计见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 与 [docs/DATA_PIPELINE.md](docs/DATA_PIPELINE.md)；第一次上手 / 交接看 [docs/ONBOARDING.md](docs/ONBOARDING.md)（30 分钟跑起来、改哪儿、发布与回滚、已知坑）。

## 目录

```
index.html              首页（天梯标签切换 + 统计图表 + 排行榜）
pages/                  子页面：职业天梯总览、画廊、开荒记录、其他（归档）、配色预览
pages/archive/          已下线的旧内容（H6/H7 攻略），只从「其他」页进
css/                    样式（main.css 通过 @import 组合）
js/
  main.js               入口：按页面元素条件初始化
  config.js             全局配置与错误处理
  core/                 通用工具（HTML 转义等）
  data/                 静态数据与配色表（wow-classes / specs / tier-lists / palettes）
  components/           可复用 UI（TierList / TierListTabs / Chart / 导航 / Header / Footer）
  modules/              页面级控制器（统计、WCL、画廊、灯箱、粒子）
  pages/                子页面入口（首页天梯、排名总览、配色预览）
netlify/functions/      服务端函数（CommonJS）
tools/                  Python 数据管道与校验
data/                   生成产物（page_data.json 入库；数据库与成员名单不入库）
```

## 本地预览

只预览静态页面：

```bash
python -m http.server 8080
# 打开 http://localhost:8080/
```

需要联调 Netlify Functions（画廊上传、WCL 拉取）时必须用 Netlify CLI：

```bash
npm install -g netlify-cli
netlify dev
```

> 直接用 `http.server` 时，`/.netlify/functions/*` 会 404，属预期现象。

## 数据管道

```bash
python tools/fetch_guild_roster.py --enrich   # Raider.IO 抓成员（含 ilvl / 本季 M+ 分数）
python tools/build_page_data_rio.py           # 生成 data/page_data.json（首页统计图与榜单）
python tools/validate.py                      # 校验产物（结构与合理性断言）
python tools/validate.py --strict             # 数据过期也视为失败，适合 CI

python tools/fetch_tier_lists.py              # 抓取 Wowhead 职业天梯，重写 js/data/*-tier-list.js
python tools/fetch_tier_lists.py --check      # 只比对差异（CI / 定时任务用）
```

天梯抓取按页独立成败：单页失败只沿用该页旧数据，其余页照常更新（退出码 `4`；
一个页面都没成功才是 `3`），失败页的 key 写在 `.cache/tier-lists/failed-keys.txt`。

成员统计走 Raider.IO（公开接口，无需登录）。旧的英雄榜链路（`tools/build_page_data.py` + SQLite）
保留着，但英雄榜现在要求战网登录，CI 里跑不了——口径差异见
[`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md#4-统计口径)。
天梯抓取的网络限制（wowhead 地区 403）与三种取页方式见
[`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md#11-职业天梯独立管道)。

活跃口径可用环境变量调整（默认 30 天）：

```bash
ACTIVE_DAYS=14 python tools/build_page_data_rio.py
```

注意：当前链路只需要网络的公开接口，不依赖本地数据库；旧链路的数据库与名单导出**不在版本库里**，
2026-11-26 结项时已移到归档区：`D:\dsh\_archive\20261126-yiqi-旧链路本地数据\（guild_database.db + guildmember.csv，只用旧管线做对照时才需要）。

## 环境变量

在 Netlify 站点设置中配置（本地可放 `.env`，已被忽略）：

| 变量 | 用途 | 必填 |
|---|---|---|
| `WCL_CLIENT_ID` / `WCL_CLIENT_SECRET` | WarcraftLogs OAuth | 是（开荒记录页） |
| `CLOUDINARY_CLOUD_NAME` / `CLOUDINARY_API_KEY` / `CLOUDINARY_API_SECRET` | 画廊图床 | 是（画廊页） |
| `UPLOAD_TOKEN` | 上传口令；**设置后**上传接口才要求鉴权 | 否 |
| `WOW_ARMORY_TOKEN` | 暴雪国服 armory 令牌（**仅旧链路** `mounts_crawler.py` 用，不参与建站） | 否（当前默认链路不需要） |

> 暴雪 API 令牌已经外置：仓库里不再有任何令牌，`tools/config.py` 优先读 `WOW_ARMORY_TOKEN`，
> 其次读 `tools/config.json`（已 gitignore；示例见 `tools/config.example.json`）。
> 网站本身不依赖这个令牌——静态页面只读 `data/page_data.json`。

## 开发约定

1. **颜色只有一份来源**：`css/variables.css` 的 `--class-*`；JS 里用 `resolveClassColor()`，不要新增色表。
2. **样式写在 `css/` 下**，不要在 JS 里 `createElement('style')` 注入。
3. **拼接 HTML 必须转义**：使用 `js/core/dom.js` 的 `escapeHtml` / `escapeAttr`。
4. **调试日志用 `log()`**（`js/config.js`），默认关闭；不要直接留 `console.log`。
5. **天梯排名不要手改**：跑 `tools/fetch_tier_lists.py` 重新生成 `js/data/*-tier-list.js`；
   只有新增专精时才手改 `js/data/specs.js`（图标/中文名）与脚本里的 `SPEC_BY_EN`。
6. **不要手改 `data/page_data.json`**，它由 `tools/build_page_data_rio.py` 生成。

## 测试

JS 测试只用标准库（`node:test`），不需要 `npm install`；Python 测试用 `unittest`，但会 import 抓取脚本，需要先装依赖（`pip install -r requirements.txt`，只有 requests）：

```bash
npm test          # JS + Python 全部
npm run test:js   # node --test（自动发现 tests/js/*.test.mjs）
npm run test:py   # python -m unittest discover -s tests/py
npm run check     # 测试 + 页面数据校验
```

没有 Node/npm 时的等价命令：

```bash
node --test
python -m unittest discover -s tests/py -p "test_*.py"
```

覆盖范围：

| 文件 | 覆盖内容 |
|---|---|
| `tests/js/dom.test.mjs` | HTML 转义（防注入）、`byId` 的安全降级 |
| `tests/js/icons.test.mjs` | 图标集生成、不再混入 emoji |
| `tests/js/chart.test.mjs` | 条形图/饼图的空状态、百分比、角度累计、转义 |
| `tests/js/data.test.mjs` | 职业表查询、专精注册表、**6 份天梯的专精 id 全部可解析** |
| `tests/py/test_timeutil.py` | 毫秒/秒归一化（历史 bug 的回归保护） |
| `tests/py/test_paths.py` | 路径解析不依赖 cwd |
| `tests/py/test_stats.py` | 去重规则、活跃口径、完整率、排行榜排序（旧管线） |
| `tests/py/test_build_page_data_rio.py` | RIO 口径：跨服同名不合并、字段合并、活跃并集、排行榜连续 |
| `tests/py/test_fetch_guild_roster.py` | 职业 slug 映射、从 profile_url 取服务器 slug |
| `tests/py/test_fetch_tier_lists.py` | 天梯解析：编号列表优先、分节回退、未登记专精报错、作者提取、阅读器错误页识别与抓取重试 |

CI 见 `.github/workflows/ci.yml`：推送到 `main` 或开 PR 时跑上述测试 + `tools/validate.py`；
两个定时任务 `guild-stats-refresh.yml` / `tier-list-refresh.yml` 负责自动刷新数据（见 DATA_PIPELINE §11、§12）。

## 代码检查

```bash
npm install
npm run lint          # ESLint（js/ 与 netlify/functions/）
npm run format:check  # Prettier 检查
```

> `package-lock.json` 尚未包含新增的 devDependencies，首次安装会由 `npm install` 自动补全；在此之前请勿使用 `npm ci`。
>
> 历史文件未按 Prettier 统一格式化，首次使用请先执行一次 `npm run format`，之后再以 `npm run format:check` 作为门禁。

## 部署

推送到 `main` 分支后由 Netlify 自动构建；`netlify.toml` 已声明发布目录、函数目录、Node 版本、安全响应头（含 CSP）与缓存策略。

## 自动运行（结项后的运维口径）

结项 ≠ 停机。代码不再演进，但下面这条链一直在跑，**坏了要能快速定位**：

| 环节 | 位置 | 频率 | 失败会怎样 |
|---|---|---|---|
| 成员数据刷新 | `.github/workflows/guild-stats-refresh.yml` | 每日 03:17 UTC（北京 11:17） | Actions 变红；页面数据停在上一版 |
| 天梯数据刷新 | `.github/workflows/tier-list-refresh.yml` | **周一 + 周四** 各一次（北京 09:23 / 17:23） | 单页失败：该页停在上一版、其余照常提交，job summary 里点名 + `::warning::`（作业仍绿）；一个页面都没成功：Actions 变红 + 上传 `tier-list-pages` artifact |
| 构建与发布 | Netlify 站点 `yiqi-guild`（`https://yiqi-guild.netlify.app`） | 每次 `main` 有新提交 | Netlify 侧构建失败，需看 Netlify 面板 |
| README 提到的孤儿站 | Netlify 站点 `yiqitest`（2025-03 测试遗留） | — | 与本项目无关，可删 |

**为什么天梯要跑两轮**：结项后无人值守，"一周只跑一次、失败就落后一整周"是不可接受的下限。
周四那轮是兜底；数据没变化时不会产生空提交。两个 cron 都避开整点（GitHub 的 schedule 在整点高峰会被延迟或丢弃）。

**数据停了先看三处**（按顺序，别猜）：
1. `gh run list --limit 5` —— 哪条红了；
2. 红的那条 → artifact / 日志里的 `Warning: … not yet fully loaded`（阅读器空壳页）、`cached snapshot`（缓存快照）或 HTTP 401（jina 按 IP 判 bad reputation，需仓库 secret `JINA_API_KEY`）；
3. 本地复跑同样命令验证是同因还是偶发：`python tools/fetch_tier_lists.py --offline --check`（离线验解析）、`python tools/validate.py`（验产物结构）。

> **已知失败模式**（2026-11 实测，修法见 `AGENTS.md` 第 5 条）：11 月天梯计划运行连续失败 3 次，
> 每次都对应一次已提交的修复 —— 11-09 单页解析出 0 个专精（加脚本内重试）、11-16 阅读器缓存快照
> （加 `X-No-Cache`）、11-23 runner IP 被 jina 判死回 401（加 `JINA_API_KEY`）。
> **11-26 结项当天手动 dispatch 又暴露一种**：`mplus-tank` 的 `/cn/` 页被阅读器跟到
> `s.amazon-adsystem.com` 广告追踪页（正文只有一行 1x1 像素），脚本内 3 轮 × 外层 2 轮全失败，
> 整批不写 → 已加"换英文版再取一次"的兜底（`guide_url_variants`）。
> **12-04、12-11 两轮又是同一页同一原因**，换英文版也没绕过去 → 12-12 改成按页独立成败
> （单页失败不再作废整批）、第 2 轮起给阅读器地址补 `?v=<epoch>` 打断缓存，CI 只用
> `--only <key>` 定点重试失败页。看到 `::warning::天梯部分失败` 就先看 artifact 里那页的
> `*.failed.md`：`Final URL` 还在站外就是同一页的老毛病，等它自己恢复或换地址；补跑命令
> `python tools/fetch_tier_lists.py --only mplus-tank`。
> 看到红先手动 `workflow_dispatch` 补跑一次；补跑仍红时按下面三处定位。

