#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天梯抓取解析测试：编号列表优先、分节结构回退、未知专精必须显式报错。

这里只测纯解析与渲染，不走网络——抓取逻辑由 .github/workflows/tier-list-refresh.yml 兜。
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import fetch_tier_lists as ftl  # noqa: E402

# 重试用例会打一堆预期内的 WARNING，测试输出里不用看见
ftl.LOG.setLevel(50)

GUIDE = ftl.GUIDES[0]

NUMBERED_PAGE = """Title: DPS Raid Rankings - Test
URL Source: https://example.com/guide
Markdown Content:
## Patch 12.1 DPS Tier List

### Filter Buttons

S

A

1.   Arms Warrior (A Tier)

2.   Devourer Demon Hunter (A+ Tier)

3.   Affliction Warlock (B Tier)
"""

HEADING_PAGE = """Title: Tank Tier List - Test
Markdown Content:
### **S-Tier Specs**
#### Blood Death Knight
### A-Tier Specs
#### Guardian Druid
#### Changelog
*   nothing to see here
### B-Tier Specs
#### Brewmaster Monk
"""

UNKNOWN_PAGE = """Title: 未知专精页
Markdown Content:
1.   Pirate Rogue (S Tier)
2.   Frost Mage (A Tier)
3.   Fire Mage (A Tier)
4.   Arcane Mage (A Tier)
"""

AUTHOR_PAGE = """Title: x
Markdown Content:
I'm not sure this is a good idea.

#### About the Author

Hi, I'm YoDa. I have been tanking since Shadowlands.
"""

# 阅读器取不到页面时的产物：正文前带 Warning 的空壳页、404 页、没有正文。
# 注意：“Why are you reporting this ad?” 是 wowhead 每个页面都带的隐藏弹窗，不是错误标志。
LAZY_PAGE = """Title: Tank Raid Rankings - Test
URL Source: https://example.com/guide
Warning: This page maybe not yet fully loaded, consider explicitly specify a timeout.

Markdown Content:

"""

NO_TITLE_PAGE = """URL Source: https://example.com/guide
Markdown Content:

"""

NOT_FOUND_PAGE = """Title: Page Not Found
URL Source: https://example.com/guide
Markdown Content:
Sorry, we couldn't find that page.
"""

# 2026-11-16 定时任务里坦克页的真实失败产物：wowhead 的匿名抓取被限流后，
# 阅读器把缓存里的广告跳转页当正文返回（标题是跳转目标，正文只有一行 1x1 追踪像素）。
AD_REDIRECT_PAGE = """Title: https://s.amazon-adsystem.com/iui3

URL Source: https://www.wowhead.com/cn/guide/classes/tier-lists/tank-rankings-mythic-plus

Final URL: https://s.amazon-adsystem.com/iui3?pid=a30f442a-e833-4300-a302-987199caf562&dcc=t

Warning: This is a cached snapshot of the original page, consider retry with caching opt-out.

Markdown Content:
A 1x1 image, likely be a tacker probe
"""


class NumberedListTest(unittest.TestCase):
    def test_编号列表优先且支持A_加档(self):
        page = ftl.parse_page(NUMBERED_PAGE, GUIDE)
        self.assertEqual(page.title, "DPS Raid Rankings - Test")
        self.assertEqual(page.tiers["A"], ["warrior|武器"])
        self.assertEqual(page.tiers["A+"], ["demon-hunter|噬灭"])
        self.assertEqual(page.tiers["B"], ["warlock|痛苦"])
        self.assertNotIn("S", page.tiers)

    def test_过滤按钮里的裸字母不会被当成层级(self):
        page = ftl.parse_page(NUMBERED_PAGE, GUIDE)
        self.assertEqual(sum(len(v) for v in page.tiers.values()), 3)


class HeadingFallbackTest(unittest.TestCase):
    def test_没有编号列表时按分节标题取(self):
        page = ftl.parse_page(HEADING_PAGE, GUIDE)
        self.assertEqual(page.tiers["S"], ["death-knight|鲜血"])
        self.assertEqual(page.tiers["A"], ["druid|守护"])
        self.assertEqual(page.tiers["B"], ["monk|酒仙"])

    def test_bold标题也能识别(self):
        page = ftl.parse_page(HEADING_PAGE, GUIDE)
        self.assertIn("S", page.tiers)


class UnknownSpecTest(unittest.TestCase):
    def test_未登记专精要报出来而不是静默丢弃(self):
        page = ftl.parse_page(UNKNOWN_PAGE, GUIDE)
        self.assertTrue(any("Pirate Rogue" in item for item in page.unknowns))
        self.assertEqual(page.tiers["A"], ["mage|冰霜", "mage|火焰", "mage|奥术"])

    def test_一条专精都解析不出时直接失败(self):
        with self.assertRaises(ValueError):
            ftl.parse_page("Title: x\nMarkdown Content:\n没有排名内容\n", GUIDE)


class AuthorTest(unittest.TestCase):
    def test_作者只在About段落里取(self):
        self.assertEqual(ftl.extract_author(AUTHOR_PAGE), "YoDa")

    def test_正文里的I_m不会被当成作者(self):
        self.assertEqual(ftl.extract_author("Markdown Content:\nI'm not sure.\n"), "Wowhead")

    def test_中文署名优先(self):
        text = "Markdown Content:\n[来自 AutomaticJak](https://x) 已更新：  2026/10/13"
        self.assertEqual(ftl.extract_author(text), "AutomaticJak")


class RenderTest(unittest.TestCase):
    def test_渲染出七个层级且导出默认变量(self):
        page = ftl.parse_page(NUMBERED_PAGE, GUIDE)
        content = ftl.render_js(GUIDE, page)
        for tier in ftl.TIER_ORDER:
            self.assertIn(f'"{tier}": {{', content)
        self.assertIn("export default dpsTierList;", content)
        self.assertIn('"sourceUrl": "https://www.wowhead.com/cn/guide/classes/tier-lists/'
                      'dps-rankings-raids"', content)


class ReaderPayloadTest(unittest.TestCase):
    """阅读器失败时也回 200（正文前留一行 Warning 或干脆是 404 页），得认出这类“假正文”。"""

    def test_正常正文通过(self):
        ftl.validate_reader_payload(NUMBERED_PAGE, GUIDE)

    def test_没有正文标记要报错(self):
        with self.assertRaises(ftl.BadPayloadError):
            ftl.validate_reader_payload("Title: x\n没有任何正文\n", GUIDE)

    def test_渲染未完成的Warning当成取页失败(self):
        with self.assertRaises(ftl.BadPayloadError) as ctx:
            ftl.validate_reader_payload(LAZY_PAGE, GUIDE)
        # 原文跟着异常走，失败时要能落盘排查
        self.assertIn("Warning: This page maybe not yet fully loaded", ctx.exception.text)

    def test_没有标题当成取页失败(self):
        with self.assertRaises(ftl.BadPayloadError):
            ftl.validate_reader_payload(NO_TITLE_PAGE, GUIDE)

    def test_404页当成取页失败(self):
        with self.assertRaises(ftl.BadPayloadError):
            ftl.validate_reader_payload(NOT_FOUND_PAGE, GUIDE)

    def test_跳到站外广告页当成取页失败(self):
        with self.assertRaises(ftl.BadPayloadError) as ctx:
            ftl.validate_reader_payload(AD_REDIRECT_PAGE, GUIDE)
        self.assertIn("站外", str(ctx.exception))
        self.assertIn("s.amazon-adsystem.com", str(ctx.exception))

    def test_Final_URL是wowhead时正常通过(self):
        text = "Title: x\nFinal URL: https://www.wowhead.com/cn/guide/classes/tier-lists/x\n" + \
               "Markdown Content:\n正文"
        ftl.validate_reader_payload(text, GUIDE)

    def test_正文里的举报广告弹窗不算错误页(self):
        # 实测正常页面 50KB 也含这段文字，按字样判死会把好页面全判成失败
        text = NUMBERED_PAGE + "\n## Why are you reporting this ad?\n\nPlease make a selection.\n"
        ftl.validate_reader_payload(text, GUIDE)
        self.assertEqual(len(ftl.parse_page(text, GUIDE).tiers["B"]), 1)


class FakeResponse:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


class HttpGetTest(unittest.TestCase):
    """取页层的两件事：阅读器请求要带绕过缓存的头，失败信息要带上限流原因。"""

    def test_阅读器请求带不走缓存头(self):
        class Session:
            def __init__(self):
                self.calls = []

            def get(self, url, timeout=None, headers=None):
                self.calls.append((url, headers))
                return FakeResponse(200, NUMBERED_PAGE)

        session = Session()
        ftl.fetch_guide(session, GUIDE, "reader", 10)
        self.assertEqual(session.calls[0][1], {"X-No-Cache": "true"})

    def test_403要把阅读器正文里的原因带出来(self):
        body = ('{"code":403,"name":"AbuseAlleviationError","message":'
                '"Anonymous access to domain www.wowhead.com blocked"}')

        class Session:
            def get(self, url, timeout=None, headers=None):
                return FakeResponse(403, body)

        with self.assertRaises(ftl.FetchError) as ctx:
            ftl.http_get(Session(), "https://r.jina.ai/x", 10)
        self.assertIn("AbuseAlleviationError", str(ctx.exception))

    def test_有key时阅读器请求带Authorization(self):
        """2026-11-23：runner 的匿名请求被 jina 判成 bad IP reputation，只能靠 key 走授权额度。"""
        os.environ[ftl.JINA_API_KEY_ENV] = "jina_test_key"
        try:
            self.assertEqual(
                ftl.reader_headers(),
                {"X-No-Cache": "true", "Authorization": "Bearer jina_test_key"},
            )
        finally:
            del os.environ[ftl.JINA_API_KEY_ENV]

    def test_401要提示缺JINA_API_KEY且不重试(self):
        calls = []

        class Session:
            def get(self, url, timeout=None, headers=None):
                calls.append(url)
                return FakeResponse(401, '{"code":401,"name":"AuthenticationRequiredError"}')

        with self.assertRaises(ftl.FetchError) as ctx:
            ftl.http_get(Session(), "https://r.jina.ai/x", 10)
        self.assertIn(ftl.JINA_API_KEY_ENV, str(ctx.exception))
        self.assertEqual(len(calls), 1, "401 是匿名额度被拒，重试没有意义")


class RetryTest(unittest.TestCase):
    """限流 / 没渲染出来是临时故障：重试到用尽次数才判死。"""

    def test_取页错误后重试成功(self):
        calls = []

        def fetch():
            calls.append(1)
            if len(calls) == 1:
                raise ftl.BadPayloadError("空壳页", LAZY_PAGE)
            return NUMBERED_PAGE

        page, text = ftl.fetch_and_parse(GUIDE, fetch, attempts=3, sleep=0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(text, NUMBERED_PAGE)
        self.assertEqual(page.tiers["A"], ["warrior|武器"])

    def test_重试次数用尽才抛出(self):
        calls = []

        def fetch():
            calls.append(1)
            return "Title: x\nMarkdown Content:\n没有排名内容\n"

        with self.assertRaises(ftl.FetchError):
            ftl.fetch_and_parse(GUIDE, fetch, attempts=3, sleep=0)
        self.assertEqual(len(calls), 3)

    def test_全轮失败留下抓到的原文(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / "raid-tank.failed.md"
            with self.assertRaises(ftl.FetchError):
                ftl.fetch_and_parse(GUIDE, lambda: LAZY_PAGE, attempts=2, sleep=0, dump_path=dump)
            self.assertTrue(dump.exists())
            self.assertIn("Warning: This page maybe not yet fully loaded", dump.read_text(encoding="utf-8"))


class VariantFallbackTest(unittest.TestCase):
    """2026-11-26：单页正文被广告跳转顶掉时，换语言版本再取一次，别让整批失败。"""

    def test_中文页被广告劫持时改试英文页(self):
        class Session:
            def __init__(self):
                self.calls = []

            def get(self, url, timeout=None, headers=None):
                self.calls.append(url)
                if "/cn/" in url:
                    return FakeResponse(200, AD_REDIRECT_PAGE)
                return FakeResponse(200, NUMBERED_PAGE)

        session = Session()
        text = ftl.fetch_guide(session, GUIDE, "reader", 10)
        self.assertEqual(len(session.calls), 2)
        self.assertIn("/cn/", session.calls[0])
        self.assertNotIn("/cn/", session.calls[1])
        self.assertIn("Markdown Content:", text)

    def test_两个版本都失败时报出最后一次错误(self):
        class Session:
            def get(self, url, timeout=None, headers=None):
                return FakeResponse(200, AD_REDIRECT_PAGE)

        with self.assertRaises(ftl.BadPayloadError) as ctx:
            ftl.fetch_guide(Session(), GUIDE, "reader", 10)
        self.assertIn("站外", str(ctx.exception))

    def test_备用地址只有_cn_页才有(self):
        self.assertEqual(len(ftl.guide_url_variants(GUIDE)), 2)
        self.assertNotIn("/cn/", ftl.guide_url_variants(GUIDE)[1])
        en_guide = ftl.Guide("en", "x", "x.js", "x", "https://www.wowhead.com/guide/x")
        self.assertEqual(ftl.guide_url_variants(en_guide), [en_guide.url])

    def test_第二轮重试给阅读器地址补一次性查询串(self):
        """同一个地址重复三次只是重复命中同一份缓存（2026-12-11）。"""

        class Session:
            def __init__(self):
                self.calls = []

            def get(self, url, timeout=None, headers=None):
                self.calls.append(url)
                return FakeResponse(200, NUMBERED_PAGE)

        session = Session()
        ftl.fetch_guide(session, GUIDE, "reader", 10, attempt=2)
        self.assertIn("?v=", session.calls[0])

    def test_第一轮不加查询串(self):
        class Session:
            def __init__(self):
                self.calls = []

            def get(self, url, timeout=None, headers=None):
                self.calls.append(url)
                return FakeResponse(200, NUMBERED_PAGE)

        session = Session()
        ftl.fetch_guide(session, GUIDE, "reader", 10)
        self.assertNotIn("?v=", session.calls[0])


class PartialFailureTest(unittest.TestCase):
    """2026-12-11：单页失败不能作废整批数据（mplus-tank 一页坏了，5 份好数据跟着丢了一周）。"""

    def _run(self, tmp: str, missing: list) -> int:
        cache = Path(tmp) / "cache"
        data = Path(tmp) / "data"
        cache.mkdir()
        data.mkdir()
        for guide in ftl.GUIDES:
            if guide.key in missing:
                continue
            (cache / f"{guide.key}.md").write_text(NUMBERED_PAGE, encoding="utf-8")
        with mock.patch.object(ftl, "DATA_DIR", data):
            return ftl.main(["--offline", "--cache-dir", str(cache)]), data, cache

    def test_一页失败时其余照常写盘(self):
        missing = [ftl.GUIDES[-1].key]
        with tempfile.TemporaryDirectory() as tmp:
            rc, data, cache = self._run(tmp, missing)
            self.assertEqual(rc, 4, "部分失败要回 4，不能回 3")
            written = sorted(path.name for path in data.glob("*.js"))
            expected = sorted(g.out_file for g in ftl.GUIDES if g.key not in missing)
            self.assertEqual(written, expected)
            self.assertEqual(
                (cache / "failed-keys.txt").read_text(encoding="utf-8").strip(),
                missing[0],
                "失败 key 要留给 CI 用 --only 重试",
            )

    def test_全部失败才回3(self):
        missing = [guide.key for guide in ftl.GUIDES]
        with tempfile.TemporaryDirectory() as tmp:
            rc, data, _ = self._run(tmp, missing)
            self.assertEqual(rc, 3)
            self.assertEqual(list(data.glob("*.js")), [])

    def test_没有失败时清掉旧的失败记录(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            data = Path(tmp) / "data"
            cache.mkdir()
            data.mkdir()
            stale = cache / "failed-keys.txt"
            stale.write_text("mplus-tank\n", encoding="utf-8")
            for guide in ftl.GUIDES:
                (cache / f"{guide.key}.md").write_text(NUMBERED_PAGE, encoding="utf-8")
            with mock.patch.object(ftl, "DATA_DIR", data):
                rc = ftl.main(["--offline", "--cache-dir", str(cache)])
            self.assertEqual(rc, 0)
            self.assertFalse(stale.exists(), "上一轮的失败记录不能留到本轮")


if __name__ == "__main__":
    unittest.main()
