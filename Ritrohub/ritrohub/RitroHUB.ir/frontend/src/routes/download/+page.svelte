<script lang="ts">
  /**
   * /download — the launcher download page (release 115). The Windows installer is the
   * latest public release from the34kip/Ritro-launcher-v2 (the site's launcher-site
   * workflow mirrors it at /launcher/RitroLauncher-Setup.exe for the version file).
   * Black ground, square, no borders.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { breadcrumbLd } from '$lib/seo';

  const INSTALLER_URL = 'https://github.com/the34kip/Ritro-launcher-v2/releases/latest/download/RitroLauncher-Setup.exe';
  const INFO_URL = '/launcher/launcher.json';

  const TITLE = 'دانلود لانچر ریتروهاب برای ویندوز';
  const DESCRIPTION = 'دانلود لانچر ریتروهاب برای ویندوز ۱۰ و ۱۱؛ بازی، مود و فارسی‌ساز رو توی خود برنامه ببین و دانلود کن و دستاوردهای بازیهات همگام شن.';

  let info = $state<{ version?: string; size_bytes?: number }>({});

  $effect(() => {
    if (typeof fetch !== 'function') return;
    let alive = true;
    fetch(INFO_URL, { cache: 'no-store' })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => { if (alive && data) info = data; })
      .catch(() => {});
    return () => { alive = false; };
  });

  const FEATURES = [
    { title: 'فروشگاه و کتابخانه', text: 'بازی‌ها، مودها و فارسی‌سازهای ریتروهاب توی خود لانچر؛ هر چی نصب کنی داخل کتابخانه‌ات می‌مونه.' },
    { title: 'دانلود داخل برنامه', text: 'فایل‌های بازی رو داخل لانچر بگیر و پیشرفتش رو ببین.' },
    { title: 'دستاوردها', text: 'دستاوردهای بازیهات همگام می‌شن و توی حساب ریتروهابت ذخیره می‌مونن.' },
    { title: 'نصب‌کنندهٔ ویندوز', text: 'نصب با مسیر دلخواه، میانبر منوی استارت و حذف‌کننده؛ برای ویندوز ۱۰ و ۱۱ (۶۴ بیتی).' }
  ];

  const STEPS = [
    'فایل RitroLauncher-Setup.exe را دانلود و اجرا کن.',
    'مسیر نصب را انتخاب کن و میانبر منوی استارت را بگذار.',
    'بعد از نصب، لانچر را باز کن و وارد حساب ریتروهابت شو.'
  ];
</script>

<Seo
  title={TITLE}
  description={DESCRIPTION}
  path="/download"
  keywords="دانلود لانچر, لانچر ریتروهاب, Ritro Launcher, لانچر بازی, دانلود بازی ویندوز"
  jsonld={breadcrumbLd([{ name: 'دانلود لانچر', path: '/download' }])}
/>

<section class="page-wrap dlp-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / LAUNCHER</span>
    <h1>دانلود لانچر ریتروهاب</h1>
    <p class="lead">لانچر دسکتاپ ریتروهاب برای ویندوز: یک جا بازی، مود و فارسی‌ساز رو ببین، کتابخانه و دستاوردها رو نگه دار و فایل‌ها رو مستقیم روی ویندوزت دانلود کن.</p>
    <div class="dlp-actions">
      <a class="btn" href={INSTALLER_URL} download>
        <img class="px-icon" src="/assets/icons/pixel/download.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        دانلود برای ویندوز
      </a>
      {#if info.version}<span class="dlp-version">نسخهٔ {info.version}</span>{/if}
    </div>
    <p class="dlp-meta muted">ویندوز ۱۰ و ۱۱ (۶۴ بیتی) · حدود ۵ مگابایت · نصب‌کنندهٔ رسمی Ritro Launcher</p>
  </header>

  <section class="dlp-block">
    <h2>چی داره</h2>
    <ul class="dlp-list">
      {#each FEATURES as item (item.title)}
        <li><b>{item.title}</b><span>{item.text}</span></li>
      {/each}
    </ul>
  </section>

  <section class="dlp-block">
    <h2>چطور نصب کنم</h2>
    <ol class="dlp-steps">
      {#each STEPS as step (step)}
        <li>{step}</li>
      {/each}
    </ol>
  </section>

  <p class="dlp-back muted">دنبال خود بازی‌ها و فارسی‌سازها می‌گردی؟ <a href="/downloads">همهٔ دانلودها</a></p>
</section>

<style>
  .dlp-page{display:grid;gap:var(--s5)}
  .dlp-actions{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s2)}
  .dlp-version{font-size:var(--fs-meta);color:var(--accent);font-weight:700}
  .dlp-meta{margin:0;font-size:var(--fs-cap)}
  .dlp-block{display:grid;gap:var(--s3)}
  .dlp-block h2{font-size:var(--fs-h2)}
  .dlp-list{list-style:none;margin:0;padding:0;display:grid;gap:var(--s2)}
  .dlp-list li{display:grid;gap:2px;padding:var(--s3);background:var(--surface-2)}
  .dlp-list b{color:var(--ink)}
  .dlp-list span{font-size:var(--fs-meta);color:var(--w-56)}
  .dlp-steps{margin:0;padding-inline-start:1.4em;display:grid;gap:var(--s2);max-width:var(--measure)}
  .dlp-back{margin:0;font-size:var(--fs-cap)}
  .dlp-back a{color:var(--accent)}
</style>
