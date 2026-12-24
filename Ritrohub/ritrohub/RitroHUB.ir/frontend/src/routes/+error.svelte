<script lang="ts">
  import { page } from '$app/state';
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_NOINDEX } from '$lib/seo';

  let { status } = $props();
  // 404 shows the owner's own hand-drawn drawing; every other status stays one quiet line,
  // because the drawing says «Not Found» and nothing else. The page is noindex either way.
  let missing = $derived((status ?? 404) === 404);
  let title = $derived(missing ? 'این صفحه پیدا نشد | ریتروهاب' : 'خطا در بارگذاری صفحه | ریتروهاب');
</script>

<Seo {title} description="این نشانی در ریتروهاب وجود ندارد یا بارگذاری آن ناموفق بود." path={page.url.pathname} robots={ROBOTS_NOINDEX} />

<section class="page-wrap error-page">
  <span class="eyebrow">RITRO / ERROR</span>
  {#if missing}
    <h1 class="visually-hidden">این صفحه پیدا نشد</h1>
    <!-- the owner's artwork: white ink on the page's own black, so it sits on it, not in it; cropped to the drawing, ?v=3 busts the old cached copy -->
    <img class="art" src="/assets/404-art.png?v=3" alt="صفحه پیدا نشد" width="689" height="740" loading="eager" decoding="async" />
    <p class="muted">این صفحه نیست، شاید آدرس عوض شده. میتونی برگردی به خونه یا فهرست دانلودها رو ببینی</p>
  {:else}
    <h1>{status ?? 'خطا'}</h1>
    <p class="muted">موقع باز کردن این صفحه یه مشکلی پیش اومد؛ یه بار دیگه بزن. اگه بازم همین شد، از <a href="/support">پشتیبانی</a> بگو</p>
  {/if}
  <div class="actions">
    <a class="btn" href="/">برگرد به خونه</a>
    <a class="btn secondary" href="/downloads">دیدن دانلودها</a>
    <a class="about-link" href="/about">ریتروهاب چیه؟</a>
  </div>
</section>

<style>
/* The 404 / error screen: the drawing, one sentence that says what to do, two ways out.
   Nothing else, and no shadow or glow around the artwork. */
.visually-hidden{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
.error-page{max-width:var(--measure);margin:0 auto;padding-top:var(--s7);display:grid;justify-items:center;text-align:center;gap:var(--s2)}
.art{display:block;width:100%;max-width:300px;height:auto;margin:var(--s3) auto 0;border-radius:0}
.error-page h1{font-family:var(--face-display);font-size:var(--fs-display);margin:var(--s1) 0;font-variant-numeric:tabular-nums}
.error-page p{max-width:46ch;line-height:var(--lh-body);font-size:var(--fs-meta);color:var(--w-72);margin:0}
.error-page p a{color:var(--ink);border-bottom:0}
.actions{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s4);justify-content:center}
.about-link{font-size:var(--fs-cap);color:var(--w-56);align-self:center;padding:0 6px;border-bottom:0}
.about-link:hover{color:var(--ink)}
</style>
