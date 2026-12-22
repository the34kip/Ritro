<script lang="ts">
  /**
   * /guides/[slug] — one guide, its own URL, its own Article + BreadcrumbList markup.
   *
   * The body is plain typed data from $lib/guides.ts: paragraphs, h2/h3, lists and a quiet
   * note. The desktop table of contents is plain anchor links built from the h2 blocks, so it
   * works with no JavaScript at all. No dates are emitted: the guides carry none.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { findGuide, guideBodyText, guideMinutes, guideToc, guides, type Guide } from '$lib/guides';
  import { guideArticleLd, guidePath, breadcrumbLd, plainText } from '$lib/seo';

  type RenderBlock = {
    type: string;
    text?: string;
    items?: string[];
    href?: string;
    linkLabel?: string;
  };

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let guide = $derived<Guide>(data.guide);
  let blocks = $derived(guide.blocks as unknown as RenderBlock[]);
  let toc = $derived(guideToc(guide));
  let minutes = $derived(guideMinutes(guide));
  let path = $derived(guidePath(guide.slug));
  let pageTitle = $derived(`${guide.title} | راهنمای ریتروهاب`);
  let position = $derived(guides.findIndex((row) => row.slug === guide.slug));
  let prev = $derived(position > 0 ? guides[position - 1] : null);
  let next = $derived(position >= 0 && position < guides.length - 1 ? guides[position + 1] : null);
  let related = $derived((guide.related ?? []).map((slug) => findGuide(slug)).filter((row): row is Guide => Boolean(row)));
</script>

<Seo
  title={pageTitle}
  description={plainText(guide.summary || guide.intro, 220)}
  {path}
  type="article"
  {locale}
  jsonld={[
    guideArticleLd({
      slug: guide.slug,
      title: guide.title,
      summary: guide.summary,
      intro: guide.intro,
      bodyText: guideBodyText(guide),
      topic: guide.topic
    }),
    breadcrumbLd([
      { name: 'راهنما', path: '/guides' },
      { name: guide.title, path }
    ])
  ]}
/>

<section class="page-wrap guide-page">
  <nav class="crumbs" aria-label="مسیر صفحه">
    <a href="/">{locale === 'en' ? 'Home' : 'خانه'}</a>
    <span aria-hidden="true">›</span>
    <a href="/guides">{locale === 'en' ? 'Guides' : 'راهنما'}</a>
    <span aria-hidden="true">›</span>
    <span class="crumb-here" aria-current="page">{guide.title}</span>
  </nav>

  <p class="back-guides"><a href="/guides">بازگشت به راهنماها</a></p>

  <div class="guide-layout">
    <article class="guide-article">
      <header class="guide-head">
        <span class="eyebrow">{guide.topic} · RITRO GUIDES</span>
        <h1>{guide.title}</h1>
        <p class="guide-lead">{guide.intro}</p>
        <p class="guide-meta">{minutes.toLocaleString('fa-IR')} دقیقه مطالعه</p>
      </header>

      <div class="guide-body">
        {#each blocks as block, index (index)}
          {#if block.type === 'h2'}
            <h2 id={`s-${index}`}>{block.text}</h2>
          {:else if block.type === 'h3'}
            <h3>{block.text}</h3>
          {:else if block.type === 'p'}
            <p>{block.text}</p>
          {:else if block.type === 'ul'}
            <ul>
              {#each block.items ?? [] as item (item)}<li>{item}</li>{/each}
            </ul>
          {:else if block.type === 'ol'}
            <ol>
              {#each block.items ?? [] as item (item)}<li>{item}</li>{/each}
            </ol>
          {:else if block.type === 'note'}
            <aside class="guide-note">
              {block.text}{#if block.href && block.linkLabel}
                <a href={block.href}>{block.linkLabel}</a>{/if}
            </aside>
          {/if}
        {/each}
      </div>

      <footer class="guide-foot">
        {#if related.length}
          <nav class="related-guides" aria-label="راهنماهای مرتبط">
            <h2>راهنماهای مرتبط</h2>
            <ul>
              {#each related as item (item.slug)}
                <li><a href={guidePath(item.slug)}>{item.title}</a></li>
              {/each}
            </ul>
          </nav>
        {/if}

        {#if prev || next}
          <nav class="guide-pager" aria-label="راهنماهای قبلی و بعدی">
            {#if prev}
              <a class="pager-link" href={guidePath(prev.slug)}>
                <span>راهنمای قبلی</span>
                <strong>{prev.title}</strong>
              </a>
            {:else}
              <span></span>
            {/if}
            {#if next}
              <a class="pager-link next" href={guidePath(next.slug)}>
                <span>راهنمای بعدی</span>
                <strong>{next.title}</strong>
              </a>
            {/if}
          </nav>
        {/if}

        <p class="back-guides end"><a href="/guides">بازگشت به راهنماها</a></p>
      </footer>
    </article>

    {#if toc.length > 1}
      <aside class="guide-toc" aria-label="فهرست این راهنما">
        <nav>
          <p class="toc-title">توی این راهنما</p>
          <ol>
            {#each toc as row (row.id)}
              <li><a href={`#${row.id}`}>{row.text}</a></li>
            {/each}
          </ol>
        </nav>
      </aside>
    {/if}
  </div>
</section>

<style>
.guide-page{display:grid;gap:var(--s4)}
.crumbs{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:var(--fs-cap);color:var(--w-38);margin-bottom:var(--s3)}
.crumbs a{color:var(--w-56)}
.crumbs a:hover{color:var(--ink)}
.crumb-here{color:var(--w-38);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.back-guides{margin:0 0 var(--s4);font-size:var(--fs-cap)}
.back-guides a{color:var(--w-72);border-bottom:0;min-height:28px;display:inline-flex;align-items:center}
.back-guides a:hover{color:var(--ink)}
.back-guides.end{margin:var(--s5) 0 0}

.guide-layout{display:grid;grid-template-columns:minmax(0,1fr) 200px;gap:var(--s7);align-items:start}
.guide-article{max-width:68ch;min-width:0}
.guide-head{margin-bottom:var(--s5)}
.guide-head h1{font-family:var(--face-display);font-size:var(--fs-display);line-height:1.45;margin:var(--s2) 0 var(--s4);overflow-wrap:anywhere}
.guide-lead{margin:0 0 var(--s3);font-size:var(--fs-body);line-height:var(--lh-body);color:var(--w-72);max-width:68ch}
.guide-meta{margin:0;font-size:var(--fs-cap);color:var(--w-38)}

.guide-body h2{font-size:var(--fs-h2);line-height:1.55;margin:var(--s6) 0 var(--s3);scroll-margin-top:calc(var(--header-h) + var(--s4))}
.guide-body h3{font-size:var(--fs-h3);line-height:1.6;margin:var(--s4) 0 var(--s2);scroll-margin-top:calc(var(--header-h) + var(--s4))}
.guide-body p{margin:0 0 var(--s3);font-size:var(--fs-body);line-height:1.95;color:var(--w-80);overflow-wrap:anywhere}
.guide-body ul,.guide-body ol{margin:0 0 var(--s4);padding-inline-start:20px;display:grid;gap:6px;font-size:var(--fs-body);line-height:1.9;color:var(--w-80)}
.guide-body li::marker{color:var(--w-38)}
.guide-note{margin:var(--s4) 0 var(--s2);padding:var(--s3) var(--s4);border:0;border-radius:0;background:var(--surface-3);font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-72)}
.guide-note a{color:var(--ink);border-bottom:0;margin-inline-start:4px}

.guide-toc{position:sticky;top:calc(var(--header-h) + var(--s4));align-self:start}
.toc-title{margin:0 0 var(--s2);font-size:var(--fs-cap);letter-spacing:.08em;color:var(--w-38);font-weight:600}
.guide-toc ol{list-style:none;margin:0;padding:0;display:grid;gap:2px}
.guide-toc li{margin:0}
.guide-toc a{display:block;padding:4px 0;font-size:var(--fs-cap);line-height:1.75;color:var(--w-56)}
.guide-toc a:hover{color:var(--ink)}

.guide-foot{margin-top:var(--s6);padding-top:var(--s4);border-top:0}
.related-guides{margin-bottom:var(--s5)}
.related-guides h2{font-size:var(--fs-meta);margin:0 0 var(--s2);color:var(--w-56);font-family:var(--face-body);font-weight:600}
.related-guides ul{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.related-guides a{font-size:var(--fs-meta);color:var(--w-80);border-bottom:0;min-height:30px;display:inline-flex;align-items:center}
.related-guides a:hover{color:var(--ink)}

.guide-pager{display:grid;grid-template-columns:1fr 1fr;gap:var(--s3)}
.pager-link{display:grid;gap:2px;border:0;border-radius:0;padding:var(--s3) var(--s4);min-width:0}
.pager-link span{font-size:var(--fs-cap);color:var(--w-38)}
.pager-link strong{font-size:var(--fs-meta);font-weight:600;line-height:1.7;color:var(--w-80);overflow-wrap:anywhere}
.pager-link.next{text-align:end}

@media(max-width:900px){
  .guide-layout{grid-template-columns:minmax(0,1fr);gap:0}
  .guide-toc{display:none}
}
@media(max-width:560px){
  .guide-pager{grid-template-columns:1fr}
  .pager-link.next{text-align:start}
}
@media (hover:none) and (pointer:coarse){
  /* release33: the note and the previous/next cards use the same surface. */
  .guide-note{border:0 ;border-radius:0 ;background-color:var(--surface-2);padding:14px }
  .pager-link{border:0 ;border-radius:0 ;background-color:var(--surface-2);padding:12px 14px }
  .pager-link strong{font-size:var(--fs-body);font-weight:700}
  .guide-body h2{font-size:var(--fs-h2);font-weight:800}
}
</style>
