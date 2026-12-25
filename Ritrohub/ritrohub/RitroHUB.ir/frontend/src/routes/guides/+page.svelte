<script lang="ts">
  /**
   * /guides — the teaching section's index: the guides and the product notes (the old
   * /weblog notes live here as «یادداشت»). A «همه / راهنما / یادداشت» chip row filters
   * the same list; every card opens /guides/<slug>.
   */
  import { page } from '$app/state';
  import Seo from '$lib/components/Seo.svelte';
  import { guides, guideMinutes } from '$lib/guides';
  import { notes } from '$lib/weblog';
  import { guidePath, guidesCollectionLd } from '$lib/seo';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let type = $derived((page.url.searchParams.get('type') ?? '').trim());

  const TITLE_FA = 'راهنمای ریتروهاب: راهنما و یادداشت بازی، مود، فارسی ساز و دانلود';
  const DESC_FA =
    'راهنماهای کاربردی ریتروهاب دربارهٔ بازی، مود، فارسی ساز، نصب روی اندروید و کامپیوتر و امکانات سایت؛ همراه یادداشت های محصول.';

  type Card = { slug: string; title: string; summary: string; topic: string; minutes: number; isNote: boolean };

  let cards = $derived.by<Card[]>(() => {
    const guideCards: Card[] = guides.map((guide) => ({
      slug: guide.slug, title: guide.title, summary: guide.summary, topic: guide.topic,
      minutes: guideMinutes(guide), isNote: false
    }));
    const noteCards: Card[] = notes.map((note) => ({
      slug: note.slug, title: note.titleFa, summary: note.textFa, topic: 'یادداشت', minutes: 2, isNote: true
    }));
    if (type === 'guides') return guideCards;
    if (type === 'notes') return noteCards;
    return [...guideCards, ...noteCards];
  });

  let items = $derived(cards.map((card) => ({ name: card.title, path: guidePath(card.slug) })));
</script>

<Seo
  title={locale === 'en' ? 'Ritro guides: games, mods, localizations and downloads' : TITLE_FA}
  description={locale === 'en' ? 'Practical guides about games, mods, localizations, installing on Android and PC, and how Ritro works.' : DESC_FA}
  path="/guides"
  {locale}
  jsonld={guidesCollectionLd(items, { name: TITLE_FA, description: DESC_FA })}
/>

<section class="page-wrap guides-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / GUIDES</span>
    <h1>{locale === 'en' ? 'Ritro guides' : 'راهنمای ریتروهاب'}</h1>
    <p class="lead">
      {locale === 'en'
        ? 'Short, practical guides about games, mods, localizations and everything around them, beside the product notes.'
        : 'این جا هر چیزی که برای پیدا کردن، دانلود و نصب بازی، مود و فارسی ساز لازمه رو ساده توضیح دادیم؛ یادداشت های محصول هم همین جاست.'}
    </p>
  </header>

  <div class="simple-card ai-rule-notice" role="note">
    <strong>قانون هوش مصنوعی</strong>
    <p>بازیها و پروژههایی که کدشان با کمک هوش مصنوعی نوشته شده اشکالی ندارند، ولی مدلها، رابط کاربری (UI) و تصاویر نباید با هوش مصنوعی ساخته شده باشند.</p>
    <p class="muted small"><a href="/guides/ai-content-rules">راهنمای کامل قانون هوش مصنوعی</a> · <a href="/rules#ai">قوانین سایت</a></p>
  </div>

  <nav class="guide-filter" aria-label="نوع محتوا">
    <a class="chip" class:active={!type} href="/guides">همه</a>
    <a class="chip" class:active={type === 'guides'} href="/guides?type=guides">راهنما</a>
    <a class="chip" class:active={type === 'notes'} href="/guides?type=notes">یادداشت</a>
  </nav>

  {#if cards.length}
    <div class="guide-grid">
      {#each cards as card (card.slug)}
        <article class="simple-card guide-card">
          <span class="eyebrow">{card.topic}</span>
          <h2><a href={guidePath(card.slug)}>{card.title}</a></h2>
          <p class="muted">{card.summary}</p>
          <div class="card-foot">
            <span class="muted small">{card.minutes.toLocaleString('fa-IR')} دقیقه مطالعه</span>
            <a class="detail-link" href={guidePath(card.slug)}>{card.isNote ? 'خوندن یادداشت' : 'خوندن راهنما'}</a>
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <div class="empty-state"><span>چیزی این بخش نیست.</span></div>
  {/if}

  <p class="muted small">
    اگه سؤالی داشتی که جوابش این جا نبود، از <a href="/support">صفحهٔ پشتیبانی</a> بپرس.
  </p>
</section>

<style>
  .guides-page{display:grid;gap:var(--s4)}
  .guide-filter{display:flex;flex-wrap:wrap;gap:var(--s2)}
  .guide-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:var(--s3)}
  .guide-card{display:grid;gap:var(--s2);align-content:start}
  .guide-card h2{font-size:var(--fs-h3);margin:0}
  .guide-card h2 a:hover{color:var(--accent)}
  .guide-card p{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body)}
  .card-foot{display:flex;align-items:center;justify-content:space-between;gap:var(--s2);flex-wrap:wrap}
  .guides-page > p a{color:var(--accent)}
  .ai-rule-notice{display:grid;gap:4px;padding:12px 14px}
  .ai-rule-notice strong{font-size:var(--fs-meta);color:var(--ink)}
  .ai-rule-notice p{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80)}
  .ai-rule-notice a{color:var(--accent)}
</style>
