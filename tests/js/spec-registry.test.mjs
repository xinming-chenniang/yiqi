/**
 * 专精注册表的跨文件一致性。
 *
 * 这里补的是 data.test.mjs 够不到的三处：
 *   1. js/data/specs.js（渲染用）⟷ tools/wow_terms.py 的 SPEC_BY_EN（抓取用）
 *      两边必须一一对应。fetch_tier_lists.py 只在"跑抓取"时校验 B→A（英文映射指向已登记 id），
 *      没人跑抓取就没人发现；A→B（登记了专精却没有英文映射）以前完全没有地方报。
 *      这个测试在每次 npm run check 时把两个方向都查一遍。
 *   2. /img/specs/ 下的自托管图标：文件漏了，线上是裂图，没有任何构建会报错。
 *   3. 图标域名不在 netlify.toml 的 CSP img-src 里：线上静默被拦，本地裸开 HTML 看不出来。
 */

import { test, describe } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { SPECS } from '../../js/data/specs.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

/** 从 wow_terms.py 里抠出 SPEC_BY_EN（英文专精名 → 'slug|专精中文'）。 */
function readSpecByEn() {
  const text = readFileSync(resolve(ROOT, 'tools/wow_terms.py'), 'utf8');
  // 必须锚定行首：模块 docstring 里也出现过 SPEC_BY_EN 这个字样，
  // 不锚定的 [^=]* 会跨行一路吃到 CLASS_EN_TO_SLUG 的赋值上。
  const block = text.match(/^SPEC_BY_EN[^\n=]*=\s*\{([\s\S]*?)\n\}/m);
  assert.ok(block, 'tools/wow_terms.py 里找不到 SPEC_BY_EN 字典，测试需要跟着改');

  const pairs = new Map();
  for (const line of block[1].split('\n')) {
    const pair = line.match(/^\s*"([^"]+)"\s*:\s*"([^"]+)"\s*,?\s*$/);
    if (pair) pairs.set(pair[1], pair[2]);
  }
  assert.ok(pairs.size > 0, 'SPEC_BY_EN 解析出 0 条，多半是格式变了');
  return pairs;
}

/** 从 netlify.toml 的 CSP 里取出 img-src 白名单（去掉协议，只比 host）。 */
function readCspImgHosts() {
  const toml = readFileSync(resolve(ROOT, 'netlify.toml'), 'utf8');
  const directive = toml.match(/img-src([^;"]*);/);
  assert.ok(directive, 'netlify.toml 的 CSP 里找不到 img-src 指令');

  return new Set(
    directive[1]
      .trim()
      .split(/\s+/)
      .filter((token) => token.includes('//'))
      .map((token) => token.replace(/^[a-z]+:\/\//i, ''))
  );
}

describe('specs.js ⟷ wow_terms.py SPEC_BY_EN', () => {
  const byEn = readSpecByEn();
  const registered = new Set(Object.keys(SPECS));

  test('每个英文映射都指向已登记的专精 id', () => {
    const dangling = [...byEn].filter(([, id]) => !registered.has(id)).map(([en, id]) => `${en} → ${id}`);
    assert.deepEqual(dangling, [], 'SPEC_BY_EN 里有 specs.js 没登记的 id；先补 js/data/specs.js 注册表');
  });

  test('每个已登记专精都有英文映射', () => {
    const mapped = new Set(byEn.values());
    const missing = [...registered].filter((id) => !mapped.has(id));
    assert.deepEqual(missing, [], 'specs.js 里有专精没有英文映射；不补 tools/wow_terms.py 的话，天梯里出现它会整页解析失败');
  });
});

describe('专精图标', () => {
  test('/img/specs/ 下的自托管图标都在磁盘上', () => {
    const missing = [];
    for (const [id, spec] of Object.entries(SPECS)) {
      if (!spec.icon.startsWith('/img/')) continue;
      if (!existsSync(resolve(ROOT, `.${spec.icon}`))) missing.push(`${id} → ${spec.icon}`);
    }
    assert.deepEqual(missing, [], '图标文件不存在；补图或改 specs.js 里的路径');
  });

  test('外部图标域名都在 CSP img-src 白名单里', () => {
    const allowed = readCspImgHosts();
    const outside = new Set();
    for (const [id, spec] of Object.entries(SPECS)) {
      if (!/^https?:\/\//.test(spec.icon)) continue;
      const host = new URL(spec.icon).host;
      if (!allowed.has(host)) outside.add(`${host}（${id}）`);
    }
    assert.deepEqual([...outside], [], '这些域名不在 img-src 里，线上会被静默拦掉；改 netlify.toml 的 CSP');
  });
});
