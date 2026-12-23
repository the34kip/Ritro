<script lang="ts">
  /**
   * Release 104: three link groups, the brand row, the source
   * registry and the social row. The admin link is gone from public pages, the install
   * button moved here from the header, and every colour comes from the shared tokens.
   */
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { trustBadge, siteLinks, BALE_CHANNEL_URL, BALE_CHANNEL_TITLE, BOT_URL, type SiteContent, type SourceSite } from '$lib/api';

  let {
    content,
    locale = 'fa',
    sources = []
  }: { content: SiteContent; locale?: 'fa' | 'en'; sources?: SourceSite[] } = $props();

  // The launcher has no page of its own on the site; one small footer link goes straight
  // to the Windows installer of the latest public launcher release.
  const LAUNCHER_URL = 'https://github.com/the34kip/Ritro-launcher-v2/releases/latest/download/RitroLauncher-Setup.exe';

  let active = $derived((sources ?? []).filter((source) => source.name));
  let badge = $derived(trustBadge(content));
  let links = $derived(siteLinks(content));
  let telegram = $derived(links.telegram || 'https://t.me/ritro_peak');
  let email = $derived(links.contactEmail || '');

  const GROUPS = [
    {
      fa: 'کاوش',
      en: 'Explore',
      items: [
        { href: '/downloads', fa: 'دانلود‌ها', en: 'Downloads' },
        { href: '/github', fa: 'پروژه‌های گیت‌هاب', en: 'GitHub projects' },
        { href: '/collections', fa: 'مجموعه‌ها', en: 'Collections' },
        { href: '/tags', fa: 'برچسب‌ها', en: 'Tags' },
        { href: '/guides', fa: 'راهنما', en: 'Guides' },
        { href: '/bot', fa: 'ربات', en: 'Bot' }
      ]
    },
    {
      fa: 'ریتروهاب',
      en: 'Ritrohub',
      items: [
        { href: '/about', fa: 'درباره', en: 'About' },
        { href: '/rules', fa: 'قوانین', en: 'Rules' },
        { href: '/support', fa: 'پشتیبانی', en: 'Support' },
        { href: '/submit', fa: 'افزودن مود', en: 'Add mod' },
        { href: LAUNCHER_URL, fa: 'دانلود لانچر', en: 'Launcher download', external: true }
      ]
    },
    {
      fa: 'شبکه‌ها',
      en: 'Networks',
      items: [
        { href: telegram, fa: 'تلگرام', en: 'Telegram', external: true },
        { href: BALE_CHANNEL_URL, fa: 'بله', en: 'Bale', external: true },
        { href: BOT_URL, fa: 'ربات ریترو', en: 'Ritro bot', external: true },
        { href: '/rss.xml', fa: 'خوراک RSS', en: 'RSS feed', external: true },
        { href: email ? `mailto:${email}` : '/support', fa: 'ایمیل و تماس', en: 'Email and contact' }
      ]
    }
  ];

  // PWA install: shown only once the browser offers it.
  type InstallPromptEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };
  let promptEvent: InstallPromptEvent | null = null;
  let canInstall = $state(false);
  let installed = $state(false);

  onMount(() => {
    if (!browser) return;
    const onBeforeInstall = (event: Event) => {
      event.preventDefault();
      promptEvent = event as InstallPromptEvent;
      canInstall = true;
    };
    const onInstalled = () => {
      installed = true;
      canInstall = false;
      promptEvent = null;
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall);
      window.removeEventListener('appinstalled', onInstalled);
    };
  });

  async function installApp() {
    const event = promptEvent;
    if (!event) return;
    promptEvent = null;
    canInstall = false;
    try {
      await event.prompt();
      await event.userChoice;
    } catch { /* the browser refused or the prompt was already used */ }
  }
</script>

<footer class="site-footer">
  <div class="ft-wrap">
    <nav class="ft-groups" aria-label={locale === 'en' ? 'Footer links' : 'لینک‌های پایین صفحه'}>
      {#each GROUPS as g (g.en)}
        <div class="ft-group">
          <h2>{locale === 'en' ? g.en : g.fa}</h2>
          <ul>
            {#each g.items as it}
              <li>
                {#if it.external}
                  <a href={it.href} target="_blank" rel="noopener noreferrer">{locale === 'en' ? it.en : it.fa}</a>
                {:else}
                  <a href={it.href}>{locale === 'en' ? it.en : it.fa}</a>
                {/if}
              </li>
            {/each}
          </ul>
        </div>
      {/each}
    </nav>

    <div class="ft-brandrow">
      <div class="ft-brandpair">
        <a class="footer-brand" href="/" aria-label={locale === 'en' ? 'RitroHub' : 'ریتروهاب'}>
          <picture>
            <source srcset="/assets/brand/ritrohub-cat.webp?v=4" type="image/webp" />
            <img class="footer-cat" src="/assets/brand/ritrohub-cat.png?v=4" alt="" width="512" height="512" loading="lazy" decoding="async" />
          </picture>
          <picture>
            <source srcset="/assets/brand/ritrohub-logo.webp?v=4" type="image/webp" />
            <img class="footer-logotype" src="/assets/brand/ritrohub-logo.png?v=4" alt="ریتروهاب" width="519" height="161" loading="lazy" decoding="async" />
          </picture>
        </a>
        <a class="powered-by" href="https://tcnl.ir/" target="_blank" rel="noopener">
          <img src="/assets/brand/powered-by-technologist.png" alt="" width="22" height="26" loading="lazy" decoding="async" />
          <span>{locale === 'en' ? 'Powered by Technologist' : 'قدرت‌گرفته از تکنولوژیست'}</span>
        </a>
      </div>
      {#if content.donation?.enabled && content.donation.url}
        <a class="footer-support" href={content.donation.url} target="_blank" rel="noopener noreferrer">♡ {locale === 'en' ? 'Support Ritro' : 'حمایت از ریترو'}</a>
      {/if}
    </div>

    <div class="ft-legal">
      <p class="copyright">{locale === 'en' ? '© 2026 RitroHub. All rights reserved.' : '© 2026 ریتروهاب. تمام حقوق محفوظ است.'}</p>
      <p>{locale === 'en' ? 'All names and trademarks belong to their owners.' : 'همهٔ نام‌ها و نشان‌های تجاری متعلق به صاحبانشان است.'}</p>
    </div>

    <div class="ft-social">
      <a href={telegram} target="_blank" rel="noopener" aria-label={locale === 'en' ? 'Telegram' : 'تلگرام'}>
        <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M21.9 4.3 19 19.1c-.2 1-.8 1.2-1.6.8l-4.5-3.3-2.2 2.1c-.2.2-.4.4-.9.4l.3-4.6 8.4-7.6c.4-.3-.1-.5-.5-.2L6.6 13.1l-4.4-1.4c-1-.3-1-1 .2-1.4l17.3-6.7c.8-.3 1.5.2 1.2 1z"/></svg>
      </a>
      <a class="social-bale" href={BALE_CHANNEL_URL} target="_blank" rel="noopener" title={BALE_CHANNEL_TITLE} aria-label={BALE_CHANNEL_TITLE}>
        <img src="/assets/icons/pixel/bale.png" width="24" height="24" alt="" loading="lazy" decoding="async" />
      </a>
      <a class="social-bot" href={BOT_URL} target="_blank" rel="noopener noreferrer" title={locale === 'en' ? 'Ritro bot' : 'بات فارسی ساز یاب'} aria-label={locale === 'en' ? 'Ritro bot' : 'بات فارسی ساز یاب'}>
        <img src="/assets/icons/pixel/bot.png" width="24" height="24" alt="" loading="lazy" decoding="async" />
      </a>
      {#if email}
        <a href="mailto:{email}" aria-label={locale === 'en' ? 'Email' : 'ایمیل'}>
          <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M3 5h18v14H3V5zm2 2v.5l7 4.6 7-4.6V7H5zm0 3.2V17h14v-6.8l-7 4.6-7-4.6z"/></svg>
        </a>
      {/if}
      {#if canInstall && !installed}
        <button class="ft-install" type="button" onclick={installApp}>{locale === 'en' ? 'Install app' : 'نصب برنامه'}</button>
      {/if}
      {#if badge.image}
        <div class="footer-trust" aria-label={locale === 'en' ? 'Trust badge' : 'نماد اعتماد'}>
          {#if badge.url}
            <a href={badge.url} target="_blank" rel="noopener noreferrer">
              <img src={badge.image} alt={locale === 'en' ? 'Trust badge' : 'نماد اعتماد'} loading="lazy" decoding="async" />
            </a>
          {:else}
            <img src={badge.image} alt={locale === 'en' ? 'Trust badge' : 'نماد اعتماد'} loading="lazy" decoding="async" />
          {/if}
        </div>
      {/if}
    </div>

    <div class="footer-sources">
      <div class="sources-head">
        <h2>{locale === 'en' ? 'Sources' : 'منابع'}</h2>
        <p>{locale === 'en' ? 'Links and mods come from these sites, and every post shows its own source' : 'لینک‌ها و مودها از این سایت‌ها میاد و هر مطلب هم منبع خودش رو نشون می‌ده'}</p>
      </div>
      {#if active.length}
        <ul class="sources-list">
          {#each active as source (source.id)}
            <li>
              {#if source.url}
                <a href={source.url} target="_blank" rel="noopener noreferrer nofollow" title={source.name}>
                  {#if source.logo}<img src={source.logo} alt="" loading="lazy" decoding="async" />{/if}
                  <span><bdi dir="auto">{source.name}</bdi></span>
                </a>
              {:else}
                <span class="source-plain" title={locale === 'en' ? 'No link recorded for this source yet' : 'لینک این منبع هنوز ثبت نشده'}>
                  {#if source.logo}<img src={source.logo} alt="" loading="lazy" decoding="async" />{/if}
                  <span><bdi dir="auto">{source.name}</bdi></span>
                </span>
              {/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="sources-empty">{locale === 'en' ? 'No sources added yet' : 'هنوز منبعی ثبت نشده'}</p>
      {/if}
    </div>

  </div>
</footer>
