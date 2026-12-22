<script lang="ts">
  /**
   * /bot — the Telegram bot page (release 104). One heading, two lines of plain Persian,
   * one primary button and one channel button, then four short rows, three steps, the five
   * archive channels as chips and one line about the site.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { BOT_URL, BOT_CHANNEL_URL, BOT_CHANNEL_HANDLE, BOT_SITE_URL } from '$lib/api';
  import { breadcrumbLd } from '$lib/seo';

  const TITLE = 'بات فارسی ساز یاب ریترو / Ritro';
  const DESCRIPTION =
    'بات تلگرام ریترو فارسی سازها را در کانال های آرشیو و سایت پیدا می کند؛ اسم بازی را فارسی یا انگلیسی می فرستید یا در گروه ریپلای می کنید و بات جواب می دهد.';

  const CHANNELS: { handle: string; url: string }[] = [
    { handle: '@RitroPeakArchive', url: 'https://t.me/RitroPeakArchive' },
    { handle: '@Archatech_farsisaz', url: 'https://t.me/Archatech_farsisaz' },
    { handle: '@FarsiSazWorld', url: 'https://t.me/FarsiSazWorld' },
    { handle: '@farsisazgap', url: 'https://t.me/farsisazgap' },
    { handle: '@bazi_pars', url: 'https://t.me/bazi_pars' }
  ];

  const DOES: { title: string; text: string }[] = [
    { title: 'جست وجو در آرشیو و سایت', text: 'فارسی سازها را در کانال های آرشیو و سایت ریترو پیدا می کند.' },
    { title: 'اسم بازی فارسی یا انگلیسی', text: 'اسم بازی را فارسی بفرستید یا انگلیسی؛ هر کدام را پیدا کند همان را برمی گرداند.' },
    { title: 'دریافت فایل در گروه', text: 'در گروه فایل فارسی ساز را می دهد و کنار اسم منبع، لینکش را می گذارد.' },
    { title: 'جواب در پی وی و ریپلای', text: 'در پی وی جواب می دهد و در گروه به همان پیام ریپلای می کند.' }
  ];
</script>

<Seo
  title={TITLE}
  description={DESCRIPTION}
  path="/bot"
  jsonld={breadcrumbLd([{ name: 'بات فارسی ساز یاب ریترو', path: '/bot' }])}
/>

<section class="page-wrap bot-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / BOT</span>
    <div class="bot-title">
      <img class="bot-mark" src="/assets/icons/pixel/bot.png" width="56" height="56" alt="لوگوی بات ریترو" decoding="async" style="image-rendering:pixelated" />
      <h1>بات فارسی ساز یاب ریترو</h1>
    </div>
    <p class="lead">
      بات تلگرام ریترو فارسی سازها را در کانال های آرشیو و سایت پیدا می کند: اسم بازی را فارسی یا انگلیسی بفرستید یا در گروه ریپلای کنید و بات جواب می دهد.
    </p>
    <div class="bot-actions">
      <a class="btn" href={BOT_URL} target="_blank" rel="noopener noreferrer">باز کردن بات</a>
      <a class="btn secondary" href={BOT_CHANNEL_URL} target="_blank" rel="noopener noreferrer">کانال تلگرام ریترو <span dir="ltr">{BOT_CHANNEL_HANDLE}</span></a>
    </div>
  </header>

  <section class="bot-block">
    <h2>چه کار می کند</h2>
    <ul class="bot-list">
      {#each DOES as item (item.title)}
        <li><b>{item.title}</b><span>{item.text}</span></li>
      {/each}
    </ul>
  </section>

  <section class="bot-block">
    <h2>چطور استفاده کنم</h2>
    <ol class="bot-steps">
      <li>بات را به گروه اضافه کنید یا به خودش در تلگرام پیام بدهید.</li>
      <li>اسم بازی را بفرستید؛ فارسی یا انگلیسی. در گروه، روی پیام کسی که دنبال فارسی ساز است ریپلای کنید.</li>
      <li>دستور /rit و /help هم کار می کند.</li>
    </ol>
  </section>

  <section class="bot-block">
    <h2>کانال های آرشیو</h2>
    <div class="bot-channels">
      {#each CHANNELS as channel (channel.handle)}
        <a class="chip" href={channel.url} target="_blank" rel="noopener noreferrer" dir="ltr">{channel.handle}</a>
      {/each}
    </div>
  </section>

  <p class="bot-site muted">
    همه فارسی سازها و مودها روی سایت ریترو هم هست: <a href={BOT_SITE_URL} target="_blank" rel="noopener noreferrer" dir="ltr">ritrohub.ir</a>
  </p>
</section>

<style>
  .bot-page{display:grid;gap:var(--s5)}
  .bot-title{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}
  .bot-mark{width:56px;height:56px;object-fit:contain}
  .bot-actions{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s2)}
  .bot-block{display:grid;gap:var(--s3)}
  .bot-block h2{font-size:var(--fs-h2)}
  .bot-list{list-style:none;margin:0;padding:0;display:grid;gap:var(--s2)}
  .bot-list li{display:grid;gap:2px;padding:var(--s3);background:var(--surface-2)}
  .bot-list b{color:var(--ink)}
  .bot-list span{font-size:var(--fs-meta);color:var(--w-56)}
  .bot-steps{margin:0;padding-inline-start:1.4em;display:grid;gap:var(--s2);max-width:var(--measure)}
  .bot-channels{display:flex;flex-wrap:wrap;gap:var(--s2)}
  .bot-site a{color:var(--accent)}
</style>
