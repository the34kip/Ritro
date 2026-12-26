// Live listing audit: screenshots at 1440x900 and 390x844 plus a JSON diagnosis.
// Usage: AUDIT_PATHS=/A/Game/1,/B/Game/2 OUT_DIR=docs/shots/pally-cod-audit node scripts/pally_cod_audit.mjs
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
      const resp = await page.goto(BASE + itemPath, { waitUntil: 'networkidle', timeout: 90000 });
      diag.status = resp ? resp.status() : 0;
      await page.waitForTimeout(1500);
      const total = await page.evaluate(() => document.documentElement.scrollHeight);
      for (let y = 0; y < Math.min(total, 30000); y += Math.round(vp.height * 0.8)) {
        await page.evaluate((yy) => window.scrollTo(0, yy), y);
        await page.waitForTimeout(90);
      }
      await page.waitForTimeout(600);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.waitForTimeout(300);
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
        const clipped = [];
        for (const el of document.querySelectorAll('body *')) {
          const r = el.getBoundingClientRect();
          if (r.width < 1 || r.height < 1) continue;
          const cs = getComputedStyle(el);
          if (cs.position === 'fixed') continue;
          let hiddenX = true; let p = el.parentElement;
          while (p && p !== document.body) { const pcs = getComputedStyle(p); if (pcs.overflowX !== 'visible') { hiddenX = false; break; } p = p.parentElement; }
          if (hiddenX && (r.right > vw + 2 || r.left < -2)) {
            overflow.push({ tag: el.tagName, cls: String(el.className || '').slice(0, 70), left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width), text: (el.textContent || '').trim().slice(0, 50) });
          }
          if ((cs.overflowX === 'hidden' || cs.overflow === 'hidden') && el.scrollWidth > el.clientWidth + 6 && el.clientWidth > 20) {
            clipped.push({ tag: el.tagName, cls: String(el.className || '').slice(0, 70), cw: el.clientWidth, sw: el.scrollWidth, text: (el.textContent || '').trim().slice(0, 50) });
          }
        }
        const boxes = [...document.querySelectorAll('.crumb, .dl-hero, .dl-actions, .body-text, .gallery, #downloads, .info, .updates, .related, .similar, .comments, .site-header, footer')]
          .map((el) => ({ sel: String(el.className || el.id || el.tagName).slice(0, 50), ...rect(el) }));
        const firstPart = document.querySelector('#downloads .parts li');
        const partRow = firstPart ? { ...rect(firstPart), kids: [...firstPart.children].map((c) => ({ tag: c.tagName, cls: String(c.className || '').slice(0, 50), ...rect(c) })) } : null;
        const partList = [...document.querySelectorAll('#downloads .parts li')].slice(0, 40).map((li) => Math.round(li.getBoundingClientRect().height));
        const counts = {
          parts: document.querySelectorAll('#downloads .parts li').length,
          groups: document.querySelectorAll('#downloads .crack-group').length,
          galleryThumbs: document.querySelectorAll('.gallery-thumbs .thumb').length,
          companies: document.querySelectorAll('.companies .company').length,
          tags: document.querySelectorAll('.tags .tag').length,
          achievements: document.querySelectorAll('.game-ach-item').length,
          sections: document.querySelectorAll('section').length,
          h1: (document.querySelector('h1')?.textContent || '').trim(),
          h1Visible: (() => { const h = document.querySelector('h1'); if (!h) return false; const r = h.getBoundingClientRect(); return r.width > 2 && r.height > 2; })(),
          docH: document.documentElement.scrollHeight,
          docW: document.documentElement.scrollWidth,
          vw
        };
        return {
          counts, boxes, partRow, partHeights: partList, imgs,
          brokenImgs: imgs.filter((i) => !i.ok && i.shown),
          overflow: overflow.slice(0, 30),
          clipped: clipped.slice(0, 20),
          bodyText: (document.querySelector('.dl-page')?.innerText || '').slice(0, 4000)
        };
      });
      const clip = async (name, y, h) => {
        const y2 = Math.max(0, Math.min(y, Math.max(0, diag.metrics.counts.docH - 10)));
        const hh = Math.max(10, Math.min(h, diag.metrics.counts.docH - y2));
        if (hh < 10 || hh > 18000) return;
        await page.screenshot({ path: `${OUT}/${slug}-${vp.name}-${name}.jpg`, type: 'jpeg', quality: 60, fullPage: true, clip: { x: 0, y: y2, width: vp.width, height: hh } });
      };
      await clip('top', 0, Math.min(vp.height * 2, 1800));
      const boxOf = (sel) => { const b = diag.metrics.boxes.find((x) => x.sel.startsWith(sel)); return b || null; };
      for (const [name, sel] of [['hero', 'dl-hero'], ['body', 'body-text'], ['gallery', 'gallery'], ['downloads', 'dsk-downloads-box'], ['info', 'info '], ['related', 'related']]) {
        const b = boxOf(sel);
        if (b) await clip(name, Math.max(0, b.top - 70), Math.min(vp.height * 2, 1800));
      }
      const dbox = boxOf('dsk-downloads-box');
      if (dbox) await clip('dl-mid', dbox.top + Math.min(3000, dbox.h / 3), vp.height * 1.5);
      diag.fullHeight = total;
    } catch (e) {
      diag.error = String(e).slice(0, 500);
      try { await page.screenshot({ path: `${OUT}/${slug}-${vp.name}-error.png` }); } catch (e2) { /* ignore */ }
    }
    report.pages.push(diag);
    await context.close();
  }
}

fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
console.log(JSON.stringify(report.pages.map((p) => ({
  path: p.path, vp: p.vp, status: p.status, err: p.error,
  docH: p.metrics?.counts?.docH, docW: p.metrics?.counts?.docW,
  parts: p.metrics?.counts?.parts, groups: p.metrics?.counts?.groups, thumbs: p.metrics?.counts?.galleryThumbs,
  ach: p.metrics?.counts?.achievements, partRow: p.metrics?.partRow?.h, partKids: p.metrics?.partRow?.kids?.map((k) => k.tag + ':' + k.h),
  brokenImgs: p.metrics?.brokenImgs?.length, overflow: p.metrics?.overflow?.length, clipped: p.metrics?.clipped?.length,
  consoleErrors: p.consoleErrors?.length, failed: p.failedRequests?.length, bad: p.badResponses?.length
})), null, 1));
await browser.close();
