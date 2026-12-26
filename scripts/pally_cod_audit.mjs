// Live listing audit: screenshots at 1440x900 and 390x844 plus a JSON diagnosis.
// Usage: AUDIT_PATHS=/A/Game/1,/B/Game/2 OUT_DIR=docs/shots/pally-cod-audit-v2 node scripts/pally_cod_audit.mjs
import { chromium } from 'playwright';
import fs from 'node:fs';

const BASE = (process.env.BASE_URL || 'https://ritrohub.ir').replace(/\/+$/, '');
const OUT = process.env.OUT_DIR || 'docs/shots/pally-cod-audit';
const paths = (process.env.AUDIT_PATHS || '/Call_of_Duty/Game/178')
  .split(',').map((s) => s.trim()).filter(Boolean);
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ args: ['--no-sandbox'] });
const report = { base: BASE, at: new Date().toISOString(), pages: [] };
const viewports = [
  { name: 'd', width: 1440, height: 900, mobile: false },
  { name: 'm', width: 390, height: 844, mobile: true }
];

for (const itemPath of paths) {
  const slug = itemPath.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'page';
  for (const vp of viewports) {
    const context = await browser.newContext({
      viewport: { width: vp.width, height: vp.height },
      locale: 'fa-IR',
      serviceWorkers: 'block',
      isMobile: vp.mobile,
      hasTouch: vp.mobile,
      deviceScaleFactor: 1,
      reductions: { motion: 'reduce' },
      userAgent: vp.mobile
        ? 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
        : 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    });
    const page = await context.newPage();
    const diag = { path: itemPath, vp: vp.name, consoleErrors: [], pageErrors: [], failedRequests: [], badResponses: [] };
    page.on('console', (m) => { if (m.type() === 'error') diag.consoleErrors.push(m.text().slice(0, 300)); });
    page.on('pageerror', (e) => diag.pageErrors.push(String(e).slice(0, 300)));
    page.on('requestfailed', (r) => diag.failedRequests.push(`${r.method()} ${r.url().slice(0, 220)} ${r.failure()?.errorText || ''}`));
    page.on('response', (r) => { if (r.status() >= 400) diag.badResponses.push(`${r.status()} ${r.url().slice(0, 220)}`); });
    try {
      await page.addInitScript(() => {
        const s = document.createElement('style');
        s.textContent = 'html{scroll-behavior:auto !important} *{animation-duration:0s !important;transition-duration:0s !important}';
        document.addEventListener('DOMContentLoaded', () => document.head.appendChild(s));
      });
      const resp = await page.goto(BASE + itemPath, { waitUntil: 'domcontentloaded', timeout: 90000 });
      diag.status = resp ? resp.status() : 0;
      await page.waitForSelector('.dl-hero', { timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(1800);
      const total = await page.evaluate(() => document.documentElement.scrollHeight);
      for (let y = 0; y < Math.min(total, 30000); y += Math.round(vp.height * 0.8)) {
        await page.evaluate((yy) => window.scrollTo(0, yy), y);
        await page.waitForTimeout(60);
      }
      await page.waitForTimeout(500);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(250);
      diag.metrics = await page.evaluate(() => {
        const vw = window.innerWidth;
        const rect = (el) => { const r = el.getBoundingClientRect(); return { top: Math.round(r.top + window.scrollY), left: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height) }; };
        const imgs = [...document.images].map((i) => ({
          src: (i.currentSrc || i.src || '').slice(0, 300),
          ok: i.complete && i.naturalWidth > 0,
          w: i.naturalWidth, h: i.naturalHeight,
          cls: String(i.className || '').slice(0, 80),
          alt: (i.alt || '').slice(0, 60),
          ...rect(i),
          shown: i.getBoundingClientRect().width > 3 && i.getBoundingClientRect().height > 3
        }));
        const overflow = [];
        for (const el of document.querySelectorAll('body *')) {
          const r = el.getBoundingClientRect();
          if (r.width < 1 || r.height < 1) continue;
          const cs = getComputedStyle(el);
          if (cs.position === 'fixed') continue;
          let visible = true; let p = el.parentElement;
          while (p && p !== document.body) { const pcs = getComputedStyle(p); if (pcs.overflowX !== 'visible') { visible = false; break; } p = p.parentElement; }
          if (visible && (r.right > vw + 2 || r.left < -2)) {
            overflow.push({ tag: el.tagName, cls: String(el.className || '').slice(0, 70), left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width), text: (el.textContent || '').trim().slice(0, 50) });
          }
        }
        const boxes = [...document.querySelectorAll('.crumb, .dl-hero, .dl-actions, .body-text, .gallery, #downloads, .info, .updates, .related, .similar, .comments')]
          .map((el) => ({ sel: String(el.className || el.id || el.tagName).slice(0, 50), ...rect(el) }));
        const firstPart = document.querySelector('#downloads .parts li');
        const partRow = firstPart ? { ...rect(firstPart), kids: [...firstPart.children].map((c) => ({ tag: c.tagName, cls: String(c.className || '').slice(0, 40), ...rect(c) })) } : null;
        const counts = {
          parts: document.querySelectorAll('#downloads .parts li').length,
          groups: document.querySelectorAll('#downloads .crack-group').length,
          galleryThumbs: document.querySelectorAll('.gallery-thumbs .thumb').length,
          companies: document.querySelectorAll('.companies .company').length,
          tags: document.querySelectorAll('.tags .tag').length,
          achievements: document.querySelectorAll('.game-ach-item').length,
          h1: (document.querySelector('h1')?.textContent || '').trim(),
          heroSrc: (document.querySelector('img.dl-hero-art')?.getAttribute('src') || '').slice(0, 160),
          logoSrc: (document.querySelector('img.dl-hero-logo')?.getAttribute('src') || '').slice(0, 160),
          firstShot: (document.querySelector('.gallery-main img')?.getAttribute('src') || '').slice(0, 160),
          docH: document.documentElement.scrollHeight,
          docW: document.documentElement.scrollWidth,
          vw
        };
        return { counts, boxes, partRow, imgs,
          brokenImgs: imgs.filter((i) => !i.ok && i.shown),
          overflow: overflow.slice(0, 25) };
      });
      const shot = async (name, y) => {
        const y2 = Math.max(0, Math.min(y, Math.max(0, diag.metrics.counts.docH - vp.height)));
        await page.evaluate((yy) => window.scrollTo(0, yy), y2);
        await page.waitForTimeout(250);
        await page.screenshot({ path: `${OUT}/${slug}-${vp.name}-${name}.jpg`, type: 'jpeg', quality: 60 });
      };
      await shot('top', 0);
      const boxOf = (sel) => diag.metrics.boxes.find((x) => x.sel.startsWith(sel)) || null;
      for (const [name, sel] of [['body', 'body-text'], ['gallery', 'gallery'], ['downloads', 'dsk-downloads-box'], ['dl-mid', 'dsk-downloads-box'], ['info', 'info '], ['related', 'related']]) {
        const b = boxOf(sel);
        if (!b) continue;
        const yy = name === 'dl-mid' ? b.top + Math.min(1400, Math.max(0, b.h - vp.height)) : Math.max(0, b.top - 60);
        await shot(name, yy);
      }
      diag.fullHeight = total;
    } catch (e) {
      diag.error = String(e).slice(0, 500);
    }
    report.pages.push(diag);
    await context.close();
  }
}

fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 2));
console.log(JSON.stringify(report.pages.map((p) => ({
  path: p.path, vp: p.vp, err: p.error,
  counts: p.metrics?.counts, partRow: p.metrics?.partRow?.h,
  broken: p.metrics?.brokenImgs?.length, overflow: p.metrics?.overflow?.length,
  failed: p.failedRequests?.length, console: p.consoleErrors?.length
})), null, 1));
await browser.close();
