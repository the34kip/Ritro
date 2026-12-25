<script lang="ts">
  /**
   * /download — Steam-style download page for the Ritro desktop launcher (Windows) and the
   * mobile web app / APK. Versions come from static/launcher/*.json; the recent release list
   * comes from the public GitHub releases API (empty when unreachable).
   * Owner 2026-12-25: mirrors Steam's Downloads page — a stats strip (version, size, release,
   * digest), the device/manage row and a queue list.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { onMount } from 'svelte';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let launcher = $derived((data as any).launcher ?? null);
  let launcherQt = $derived((data as any).launcherQt ?? null);
  let mobile = $derived((data as any).mobile ?? null);
  let releases = $derived((data as any).releases ?? []);
  let primary = $derived(launcherQt?.file ? launcherQt : launcher);
  let isPwaReady = $state(false);

  let sizeMb = $derived.by(() => {
    const bytes = Number(primary?.size_bytes || 0);
    if (!bytes) return '';
    return (bytes / (1024 * 1024)).toFixed(1).replace('.', '٫') + ' مگابایت';
  });
  let shaShort = $derived(String(primary?.sha256 || '').slice(0, 12));

  const faDate = (iso?: string) => {
    if (!iso) return '';
    try { return new Date(iso).toLocaleDateString('fa-IR', { year: 'numeric', month: 'long', day: 'numeric' }); } catch { return iso; }
  };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  onMount(() => {
    isPwaReady = typeof navigator !== 'undefined' && 'serviceWorker' in navigator;
  });
</script>

<Seo
  title={locale === 'en' ? 'Download Ritro | Ritrohub' : 'دانلود ریترو | ریتروهاب'}
  description={locale === 'en' ? 'Download the Ritro launcher for Windows and the Ritro mobile app.' : 'دانلود لانچر ریترو برای ویندوز و نسخه موبایل ریترو.'}
  path="/download"
/>

<section class="page-wrap dl-page-wrap">
  <header class="dl-hero">
    <span class="eyebrow">RITRO / DOWNLOAD</span>
    <h1>{locale === 'en' ? 'Download Ritro' : 'دانلود ریترو'}</h1>
    <p class="lead">
      {locale === 'en'
        ? 'Play, manage your library and meet your friends from the Ritro launcher on Windows, or install the mobile web app on your phone.'
        : 'کتابخانه و بازی هایت را از لانچر ریترو روی ویندوز مدیریت کن یا نسخه موبایل را روی گوشی نصب کن.'}
    </p>
  </header>

  <div class="dl-stats" aria-label="مشخصات آخرین نسخه">
    <div><span>نسخه</span><strong><bdi dir="ltr">{primary?.version || '-'}</bdi></strong></div>
    <div><span>حجم</span><strong>{sizeMb || '-'}</strong></div>
    <div><span>انتشار</span><strong>{primary?.released_at ? faDate(primary.released_at) : '-'}</strong></div>
    <div><span>SHA-256</span><strong><bdi dir="ltr">{shaShort ? shaShort + '…' : '-'}</bdi></strong></div>
  </div>

  <div class="dl-manage">
    <span class="dl-manage-label">مدیریت دانلودها برای</span>
    <span class="dl-device">این دستگاه<span class="dl-device-sub"> · ویندوز</span></span>
    <span class="dl-auto">بهروزرسانی خودکار فعال</span>
  </div>

  <div class="dl-cards">
    <article class="dl-card">
      <div class="dl-card-head">
        <img src="/assets/icons/pixel/gamepad.png" width="36" height="36" alt="" />
        <div>
          <h2>ویندوز</h2>
          <p class="muted">Ritro Launcher برای ویندوز 10 و 11 (64 بیتی)</p>
        </div>
      </div>
      {#if primary?.file}
        <dl class="dl-facts">
          <div><dt>نسخه</dt><dd><bdi dir="ltr">{primary.version || '-'}</bdi></dd></div>
          {#if sizeMb}<div><dt>حجم</dt><dd>{sizeMb}</dd></div>{/if}
          {#if shaShort}<div><dt>SHA-256</dt><dd><bdi dir="ltr">{shaShort}…</bdi></dd></div>{/if}
          {#if primary.released_at}<div><dt>انتشار</dt><dd>{faDate(primary.released_at)}</dd></div>{/if}
        </dl>
        <a class="dl-btn" href={primary.file} download>دانلود نصب کننده (Setup.exe)</a>
        {#if launcherQt?.file && launcher?.file && launcherQt.file !== launcher.file}
          <a class="dl-link" href={launcher.file}>دانلود نسخه دیگر ({launcher.version})</a>
        {/if}
      {:else}
        <p class="muted">فایل نصب لانچر هنوز روی سایت قرار نگرفته است.</p>
      {/if}
      <ul class="dl-req">
        <li>ویندوز 10 یا 11، 64 بیتی</li>
        <li>حداقل 200 مگابایت فضای خالی</li>
        <li>اتصال اینترنت برای ورود و کتابخانه</li>
      </ul>
      {#if primary?.changelog?.length}
        <div class="dl-changes">
          <h3>تغییرات نسخه</h3>
          <ul>{#each primary.changelog as line}<li>{line}</li>{/each}</ul>
        </div>
      {/if}
    </article>

    <article class="dl-card">
      <div class="dl-card-head">
        <img src="/assets/icons/pixel/download.png" width="36" height="36" alt="" />
        <div>
          <h2>موبایل</h2>
          <p class="muted">نسخه سبک موبایل: دوستان، چت و صدا، LAN مجازی، فروشگاه RP</p>
        </div>
      </div>
      <dl class="dl-facts">
        <div><dt>وب اپ (PWA)</dt><dd>نصب از مرورگر گوشی</dd></div>
        {#if mobile?.available && mobile?.version}<div><dt>نسخه اپ</dt><dd><bdi dir="ltr">{mobile.version}</bdi></dd></div>{/if}
      </dl>
      <a class="dl-btn" href={mobile?.pwa_path || '/m'}>باز کردن نسخه موبایل و نصب PWA</a>
      {#if mobile?.available && mobile?.apk}
        <a class="dl-link" href={mobile.apk} download>دانلود فایل APK</a>
      {:else}
        <p class="muted">{mobile?.note || 'اپ اندروید به زودی؛ نسخه وب قابل نصب (PWA) در دسترس است.'}</p>
      {/if}
      <p class="muted">موبایل محتوای دانلود بازی ندارد؛ بازی ها را روی گوشی خودت نصب می کنی و اتصال بازی روی شبکه مجازی است.</p>
      {#if !isPwaReady}<p class="muted">نصب PWA از منوی مرورگر: «افزودن به صفحه اصلی».</p>{/if}
    </article>
  </div>

  {#if releases.length}
    <section class="dl-releases">
      <div class="dl-queue-head">
        <h2>در صف دانلود <small class="num">({fa(releases.length)})</small></h2>
        <span class="muted">بهروزرسانی خودکار فعال</span>
      </div>
      <div class="dl-release-list">
        {#each releases as rel}
          <article class="dl-release">
            <div class="dl-release-head">
              <strong><bdi dir="ltr">{rel.tag || rel.name}</bdi></strong>
              <span class="muted">{faDate(rel.published_at)}</span>
            </div>
            {#if rel.notes}<p class="muted">{rel.notes}</p>{/if}
            {#if rel.url}<a class="dl-link" href={rel.url} rel="noopener">صفحه انتشار در گیت هاب</a>{/if}
          </article>
        {/each}
      </div>
    </section>
  {/if}

  <section class="dl-alt">
    <h2>نسخه قبلی و ریلیزها</h2>
    <p class="muted">
      همه نسخه های لانچر در صفحه ریلیزهای گیت هاب منتشر می شوند.
      <a class="dl-link" href="https://github.com/the34kip/Ritro/releases" rel="noopener">دیدن ریلیزها</a>
    </p>
  </section>
</section>

<style>
  .dl-page-wrap { display: grid; gap: 20px; }
  .dl-hero h1 { margin: 6px 0 8px; font-size: clamp(28px, 4vw, 44px); color: #fff; }
  .dl-hero .lead { color: #c9c9c9; max-width: 720px; line-height: 1.9; margin: 0; }
  .dl-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; background: #1a1a1a; border: 1px solid #1a1a1a; }
  .dl-stats > div { background: #0b0b0b; padding: 12px 14px; display: grid; gap: 3px; min-width: 0; }
  .dl-stats span { font-size: 10.5px; letter-spacing: .12em; text-transform: uppercase; color: #9a9a9a; }
  .dl-stats strong { font-size: 15px; color: #fff; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .dl-manage { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; background: #0b0b0b; padding: 10px 14px; }
  .dl-manage-label { font-size: 12px; color: #9a9a9a; }
  .dl-device { display: inline-flex; align-items: center; min-height: 32px; padding: 0 12px; background: var(--accent, #eaeaea); color: var(--accent-ink, #000); font-size: 12.5px; font-weight: 700; }
  .dl-device-sub { opacity: .7; font-weight: 400; }
  .dl-auto { margin-inline-start: auto; font-size: 11.5px; color: #9a9a9a; }
  .dl-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  @media (max-width: 760px) { .dl-cards { grid-template-columns: 1fr; } .dl-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .dl-card { background: #0b0b0b; padding: 18px; display: grid; gap: 14px; align-content: start; }
  .dl-card-head { display: flex; align-items: center; gap: 12px; }
  .dl-card-head img { width: 36px; height: 36px; }
  .dl-card h2 { margin: 0; font-size: 20px; color: #fff; }
  .dl-card p { margin: 0; line-height: 1.8; }
  .dl-facts { margin: 0; display: grid; gap: 6px; }
  .dl-facts div { display: flex; justify-content: space-between; gap: 12px; font-size: 13px; }
  .dl-facts dt { color: #9a9a9a; margin: 0; }
  .dl-facts dd { margin: 0; color: #eaeaea; }
  .dl-btn {
    min-height: 48px; display: inline-flex; align-items: center; justify-content: center;
    background: var(--accent, #eaeaea); color: var(--accent-ink, #000); text-decoration: none;
    font-weight: 700; padding: 0 16px;
  }
  .dl-btn:active { transform: scale(.97); }
  .dl-link { color: #eaeaea; text-decoration: underline; font-size: 13px; }
  .dl-req { margin: 0; padding-inline-start: 18px; color: #c9c9c9; font-size: 13px; line-height: 2; }
  .dl-changes h3 { margin: 0 0 6px; font-size: 14px; color: #fff; }
  .dl-changes ul { margin: 0; padding-inline-start: 18px; color: #c9c9c9; font-size: 13px; line-height: 2; }
  .dl-queue-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 0 0 10px; }
  .dl-queue-head h2 { margin: 0; font-size: 20px; color: #fff; }
  .dl-queue-head small { font-size: 12px; color: #9a9a9a; font-weight: 400; }
  .dl-releases h2, .dl-alt h2 { margin: 0 0 10px; font-size: 20px; color: #fff; }
  .dl-release-list { display: grid; gap: 10px; }
  .dl-release { background: #0b0b0b; padding: 14px; display: grid; gap: 6px; }
  .dl-release-head { display: flex; justify-content: space-between; gap: 10px; align-items: center; }
  .dl-release p { margin: 0; white-space: pre-line; }
  .dl-alt p { margin: 0; }
  .muted { color: #9a9a9a; font-size: 12.5px; }
</style>
