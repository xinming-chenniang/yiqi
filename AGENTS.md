# yiqi（一起公会站点）—— 改它时容易踩的

> 出处 / 是什么 / 状态 / 处置见 `README.md`；架构与数据口径见 `docs/ARCHITECTURE.md`、
> `docs/DATA_PIPELINE.md`。本文件只写**硬约束、自检命令、验证边界**，不重复文档内容。

## 硬约束

1. **生成物不许手改**：`data/page_data.json`（`tools/build_page_data_rio.py` 生成）与
   `js/data/*-tier-list.js`（`tools/fetch_tier_lists.py` 生成）。改口径改脚本再重跑；
   手改会在下次定时任务里被覆盖，还会让 `--check` 与 CI 结果对不上。
2. **数据刷新由 Actions 提交**：`guild-stats-refresh.yml`（每日）与 `tier-list-refresh.yml`（每周），
   提交者是 `github-actions[bot]`。本地动过 `data/` 或 `js/data/` 之后先 `git pull --ff-only`
   再干活 —— 直接在旧数据上改必然冲突（2026-11-10 实测）。
3. **`js/data/*-tier-list.js` 必须留在 `.prettierignore` 里**：格式由生成器决定，
   一旦被 prettier 重排，`--check` 会永远报差异。
4. **新增专精要改两处，核对交给测试**：`js/data/specs.js`（id + 图标）、`tools/wow_terms.py` 的
   `SPEC_BY_EN`（英文名 → id）。`tests/js/spec-registry.test.mjs` 在 `npm run check` 时校验：
   两张表**双向一一对应**、`/img/specs/` 图标文件在磁盘上、外部图标域名在 CSP `img-src` 白名单里 ——
   漏了哪边都是 CI 红，不用靠记性。天梯里出现未登记专精时抓取脚本另外**直接失败**
   （宁可报警，不静默少一格）；只有新增档位（如 `A+`）才需要动 `js/components/TierList.js#TIER_ORDER`。
5. **天梯抓取的实际路径是阅读器，不是直连**：wowhead 对数据中心出口 403（本机、香港、
   GitHub runner 实测都 403），`auto` 会逐个退回 `r.jina.ai`。
   阅读器取不到页面时**也回 HTTP 200**：正文前带一行 `Warning: … not yet fully loaded` 的空壳页、
   或 404 页。所以别把它"简化"成只查 `Markdown Content:`；正文里的"举报广告"弹窗是正常页面自带的，
   不能按它判死；取页失败要重试（判据见 `validate_reader_payload` / `fetch_and_parse`）。
   **阅读器请求必须带 `X-No-Cache: true`**：它的缓存存的是"上次渲染结果"，连渲染失败的那次一起存 ——
   **不带这个头时重试等于原地打转**（多次重试只算一次）。`validate_reader_payload` 要求
   `Final URL` 落在 `wowhead.com`：**没有 Warning 的站外页**旧代码会当正常正文放行，现在直接判取页失败。
   **阅读器匿名额度按 IP 判死，CI 必须带 `JINA_API_KEY`**：runner 出口 IP 会收到
   `401 AuthenticationRequiredError / bad IP reputation`（同一页家用 IP 仍 200），
   带 `Authorization: Bearer <key>` 才走授权额度。key 由仓库 secret 注入；**本机没配也能抓**
   （退回匿名），所以"我这跑得通、CI 401"不是页面变了。
   **余量**：天梯任务一周跑两轮（周一 + 周四，cron 都避开整点 —— GitHub 的
   schedule 在整点高峰会被延迟甚至丢弃），抓取步骤外包两轮整批重试（脚本内的重试管单页解析失败，
   外层管整批失败 / runner 冷启动）。改这段时**别把双 cron、非整点、外层重试改回去**。
   单页正文被广告跳转顶掉（`Final URL` 是 `s.amazon-adsystem.com`）时，
   阅读器路径会换**英文版**再取一次（`guide_url_variants`，专精映射本来就按英文名走 `SPEC_BY_EN`）。
   别把这层当"多余请求"删掉 —— 它是不让单页失败拖垮整批的兜底。
   **这层兜底也会整层失效，处置是补跑不是改码**。中英文两版都被顶到同一个
   `s.amazon-adsystem.com/iui3`（`*.failed.md` 里 `URL Source` 已是英文版 ⇒ `guide_url_variants` 已用尽）
   时，脚本内 3 轮 × 外层 2 轮全败，按设计整批不写、退出 3 —— 这形态不是页面改版、也不是阅读器坏了。
   值班动作：`gh workflow run tier-list-refresh.yml` 手动 dispatch 补跑。别急着动 `guide_url_variants`
   加第三变体 —— 那要重开任务、打新 tag。
   **schedule 会跨天延迟**：GitHub 对低活跃仓库的 schedule 延迟很可观 ——
   **别把"周五多跑一轮"当成 cron 配错**，先对 `createdAt` 与 cron 的时区/星期。
6. **`.cache/tier-lists/` 是离线重跑缓存，别删**：改解析逻辑用 `--offline` 复跑，不联网；
   旁边的 `*.failed.md` 是最近一次失败抓到的原文，CI 作业失败时会作为 artifact 上传。
7. **CSP 白名单在 `netlify.toml`**：新增外部图片 / 脚本 / 字体域名要同时改对应 `*-src`，
   否则线上静默被拦（本地裸开 HTML 没有响应头，看不出来）。
8. **JS 测试零依赖，Python 测试要 requests**：`node --test` 只用标准库，不需要 `npm install`；
   Python 测试会 import 抓取脚本，先 `pip install -r requirements.txt`。
9. **别把 `docs/archive/` 当现状**：旧英雄榜管线（`tools/build_page_data.py`）留作对照，
   现役是 RIO 管线（`build_page_data_rio.py`）；归档文档里提到的 `js/modules/DPSTierList.js`
   早已删除（见 `docs/archive/REFACTOR_PLAN.md` P1-1），别按归档去把它补回来。

## 自检（改完必须能复跑）

```bash
pip install -r requirements.txt                       # 只有 requests
npm run check                                         # = test:js + test:py + data:validate
npm run lint
python tools/fetch_tier_lists.py --offline --check    # 验解析、不联网；退出码 1 = 数据有差异，4 = 有页面没缓存
```

`.github/workflows/ci.yml` 在 push / PR 时跑的就是上面这套。`actions/*` 统一钉在
**Node 24 兼容的最低主版本**（`checkout@v5` / `setup-node@v5` / `setup-python@v6` /
`upload-artifact@v6`）—— GitHub 2025-09 公告弃用 Node 20 后的动作都被自动抬到 Node 24，
钉在最低兼容主版本就不会再刷弃用提示；再升主版本先读它的 breaking changes。

## 验证边界

- 天梯解析测试**不联网**（网络那半由定时任务兜）；阅读器产物格式、Wowhead 改版这类事只有
  真实网络能验。抓取失败时先看 CI 的 `tier-list-pages` artifact，不要凭"页面结构可能变了"下结论。
- `tools/validate.py` 只管 `data/page_data.json` 的完整率与新鲜度，**不校验天梯文件**。
- 页面视觉 / 布局改动没有自动化测试，要人工开 `pages/*.html` 看；涉及 CSP 的改动必须在
  **带响应头**的环境里验，否则"本地看着正常"毫无意义。
- 发布：push `main` 后由 Netlify 自动构建（`netlify.toml` 声明发布目录、函数目录、CSP、缓存）。
  本地没有 Netlify 构建的等价物，构建失败只能看 Netlify 那边。
