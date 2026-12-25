// Live site screenshot pass (Playwright, 1440x900) for RitroHub.
// Usage: SHOT_TOKEN=<session cookie value> OUT_DIR=docs/shots/<label> node scripts/site_shots.mjs
import { chromium } from 'playwright';
import fs from 'node:fs';

const BASE = (process.env.BASE_URL || 'https://ritrohub.ir').replace(/\/+$/, '');
const OUT = process.env.OUT_DIR || 'docs/shots/latest';
const TOKEN = process.env.SHOT_TOKEN || '';
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ args: ['--no-sandbox'] });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  locale: 'fa-IR',
  serviceWorkers: 'block',
  userAgent:
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
});

if (TOKEN) {
  const host = new URL(BASE).hostname;
  await context.addCookies([
    { name: 'ritro_session', value: TOKEN, domain: host, path: '/', httpOnly: true, secure: true, sameSite: 'Lax' }
  ]);
}

const api = context.request;
let me = null;
try {
  const r = await api.get(`${BASE}/api/auth/me`);
  if (r.ok()) me = (await r.json())?.user ?? null;
} catch (e) {
  /* guest run */
}

let listingPath = process.env.LISTING_PATH || '';
if (!listingPath) {
  try {
    const r = await api.get(`${BASE}/api/feed`);
    const feed = await r.json();
    listingPath = feed?.top_picks?.[0]?.url || feed?.popular?.[0]?.url || '';
  } catch (e) {
    /* ignore */
  }
}
if (!listingPath) listingPath = '/R-E-P-O/Game/3';

const pages = [
  { name: 'home', path: '/' },
  { name: 'downloads', path: '/downloads' },
  { name: 'listing', path: listingPath },
  { name: 'tags', path: '/tags' },
  { name: 'login', path: '/login' }
];
if (me && me.public_id) pages.push({ name: 'member', path: `/member/${me.public_id}` });
pages.push({ name: 'account', path: '/account' });
pages.push({ name: 'account_library', path: '/account/library' });
pages.push({ name: 'account_favourites', path: '/account/favourites' });

const report = { base: BASE, at: new Date().toISOString(), signedIn: Boolean(me), me: me ? { id: me.id, username: me.username, public_id: me.public_id, role: me.role } : null, pages: [] };

for (const item of pages) {
  const diag = { name: item.name, path: item.path };
  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  const failed = [];
  page.on('console', (m) => {
    if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 300));
  });
  page.on('pageerror', (e) => pageErrors.push(String(e).slice(0, 300)));
  page.on('response', (r) => {
    if (r.status() >= 400) failed.push(`${r.status()} ${r.request().method()} ${r.url().slice(0, 200)}`);
  });

  let status = 0;
  try {
    const resp = await page.goto(BASE + item.path, { waitUntil: 'networkidle', timeout: 60000 });
    status = resp ? resp.status() : 0;
  } catch (e) {
    diag.gotoError = String(e).slice(0, 240);
    try {
      await page.waitForTimeout(1000);
    } catch (e2) {}
  }
  await page.waitForTimeout(1800);

  let info = null;
  try {
    info = await page.evaluate(() => {
      const imgs = [...document.images].map((i) => ({ src: i.currentSrc || i.src || '', ok: i.complete && i.naturalWidth > 0 }));
      const deviceImgs = [...document.querySelectorAll('.devices img, .devices svg')].length;
      const overflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
      return {
        title: document.title,
        url: location.href,
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
        overflow,
        docHeight: document.documentElement.scrollHeight,
        imageCount: imgs.length,
        brokenImages: imgs.filter((i) => !i.ok).map((i) => i.src).slice(0, 30),
        deviceImgs,
        hasLibraryTab: [...document.querySelectorAll('a,button,h2,h3')].some((el) => (el.textContent || '').includes('\u06a9\u062a\u0627\u0628\u062e\u0627\u0646\u0647')),
        text: (document.body.innerText || '').replace(/\n{2,}/g, '\n').slice(0, 1600)
      };
    });
  } catch (e) {
    diag.evalError = String(e).slice(0, 200);
  }

  try {
    const memberHref = await page.locator('a[href^="/member/"]').first().getAttribute('href', { timeout: 1500 });
    if (memberHref) diag.memberHref = memberHref;
  } catch (e) {}

  try {
    await page.screenshot({ path: `${OUT}/${item.name}.png`, fullPage: true });
  } catch (e) {
    diag.shotError = String(e).slice(0, 200);
  }

  diag.status = status;
  diag.finalUrl = info?.url || '';
  diag.title = info?.title || '';
  if (info) {
    diag.overflow = info.overflow;
    diag.scrollWidth = info.scrollWidth;
    diag.clientWidth = info.clientWidth;
    diag.docHeight = info.docHeight;
    diag.imageCount = info.imageCount;
    diag.brokenImages = info.brokenImages;
    diag.brokenCount = info.brokenImages.length;
    diag.deviceImgs = info.deviceImgs;
    diag.hasLibraryTab = info.hasLibraryTab;
    diag.text = info.text;
  }
  diag.consoleErrors = consoleErrors.slice(0, 10);
  diag.pageErrors = pageErrors.slice(0, 10);
  diag.failedRequests = failed.slice(0, 25);
  report.pages.push(diag);
  await page.close();
}

// A member page for the signed-in account, when /account showed its public link.
const accountDiag = report.pages.find((p) => p.name === 'account');
if (accountDiag?.memberHref && !report.pages.some((p) => p.name === 'member')) {
  const page = await context.newPage();
  const diag = { name: 'member', path: accountDiag.memberHref };
  try {
    const resp = await page.goto(BASE + accountDiag.memberHref, { waitUntil: 'networkidle', timeout: 60000 });
    diag.status = resp ? resp.status() : 0;
  } catch (e) {
    diag.gotoError = String(e).slice(0, 240);
  }
  await page.waitForTimeout(1500);
  try {
    const info = await page.evaluate(() => {
      const imgs = [...document.images].map((i) => ({ src: i.currentSrc || i.src || '', ok: i.complete && i.naturalWidth > 0 }));
      return {
        title: document.title,
        url: location.href,
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        docHeight: document.documentElement.scrollHeight,
        brokenImages: imgs.filter((i) => !i.ok).map((i) => i.src).slice(0, 30),
        text: (document.body.innerText || '').replace(/\n{2,}/g, '\n').slice(0, 1600)
      };
    });
    Object.assign(diag, { title: info.title, finalUrl: info.url, overflow: info.overflow, docHeight: info.docHeight, brokenImages: info.brokenImages, text: info.text });
  } catch (e) {}
  await page.screenshot({ path: `${OUT}/member.png`, fullPage: true }).catch(() => {});
  report.pages.push(diag);
  await page.close();
}

fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 2));
console.log(JSON.stringify({ ok: true, out: OUT, signedIn: report.signedIn, pages: report.pages.map((p) => ({ name: p.name, status: p.status, overflow: p.overflow, broken: p.brokenCount, title: p.title })) }, null, 2));
await browser.close();
