<script lang="ts">
  /**
   * Release 115: the launcher download section shown at the bottom of the homepage.
   * One square borderless block on the black ground with the site accent: title, a line
   * about the launcher, the «دانلود برای ویندوز» button (the installer from the public
   * the34kip/Ritro-launcher-v2 latest release) and a link to the /download page.
   */
  let { locale = 'fa' }: { locale?: 'fa' | 'en' } = $props();

  const INSTALLER_URL = 'https://github.com/the34kip/Ritro-launcher-v2/releases/latest/download/RitroLauncher-Setup.exe';
  const INFO_URL = '/launcher/launcher.json';

  let version = $state('');
  $effect(() => {
    if (typeof fetch !== 'function') return;
    let alive = true;
    fetch(INFO_URL, { cache: 'no-store' })
      .then((response) => (response.ok ? response.json() : null))
      .then((info) => {
        if (alive && info && info.version) version = String(info.version);
      })
      .catch(() => {});
    return () => { alive = false; };
  });

  let txt = $derived(locale === 'en' ? {
    eyebrow: 'RITRO / LAUNCHER',
    title: 'Ritrohub launcher',
    lead: 'The Windows launcher for Ritrohub: browse games, mods and Persian localizations, keep your library and achievements, and download straight to your PC.',
    button: 'Download for Windows',
    meta: 'Windows 10 and 11 (64-bit) · about 5 MB',
    version: version ? `Version ${version}` : '',
    more: 'Details and install guide'
  } : {
    eyebrow: 'RITRO / LAUNCHER',
    title: 'لانچر ریتروهاب',
    lead: 'نسخهٔ ویندوز لانچر: بازی، مود و فارسی‌ساز رو توی خود برنامه ببین، کتابخانه و دستاوردها یه جا بمونه و فایل‌ها مستقیم روی کامپیوترت دانلود شن.',
    button: 'دانلود برای ویندوز',
    meta: 'ویندوز ۱۰ و ۱۱ (۶۴ بیتی) · حدود ۵ مگابایت',
    version: version ? `نسخهٔ ${version}` : '',
    more: 'جزئیات و راهنمای نصب'
  });
</script>

<section class="launcher-section" id="launcher" aria-labelledby="launcher-title">
  <div class="launcher-box">
    <div class="launcher-copy">
      <span class="eyebrow">{txt.eyebrow}</span>
      <h2 id="launcher-title">{txt.title}</h2>
      <p class="lead">{txt.lead}</p>
    </div>
    <div class="launcher-actions">
      <a class="btn launcher-download" href={INSTALLER_URL} download>
        <img class="px-icon" src="/assets/icons/pixel/download.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        {txt.button}
      </a>
      <span class="launcher-meta">
        {#if txt.version}<b>{txt.version}</b>{/if}
        <span>{txt.meta}</span>
      </span>
      <a class="launcher-more" href="/download">{txt.more}</a>
    </div>
  </div>
</section>

<style>
  .launcher-section{width:100%;max-width:var(--content);margin:0 auto;padding:var(--s4) var(--gutter) var(--s6)}
  .launcher-box{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:var(--s4);background:var(--surface-2);padding:var(--s4)}
  .launcher-copy{display:grid;gap:var(--s2);min-width:0}
  .launcher-copy h2{font-size:var(--fs-h2);color:var(--ink);margin:0}
  .launcher-copy .lead{font-size:var(--fs-meta);margin:0}
  .launcher-actions{display:grid;justify-items:start;gap:var(--s2)}
  .launcher-download{white-space:nowrap}
  .launcher-meta{display:grid;gap:2px;font-size:var(--fs-cap);color:var(--w-56)}
  .launcher-meta b{color:var(--accent);font-weight:700}
  .launcher-more{font-size:var(--fs-cap);color:var(--accent)}
  .launcher-more:hover{text-decoration:underline}
  @media (max-width:700px){
    .launcher-box{grid-template-columns:1fr;gap:var(--s3)}
  }
</style>
