<script lang="ts">
  /**
   * /tags — the tag index. Popular registry tags with the number of listings carrying each.
   * A tag someone invented but staff has not approved never appears here; it shows only
   * on its own listing, marked as waiting.
   */
    import Seo from '$lib/components/Seo.svelte';
  import { breadcrumbLd, collectionItemsLd, collectionPageLd } from '$lib/seo';
  import type { TagItem } from '$lib/api';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let tags = $derived<TagItem[]>(data.tags ?? []);
  let query = $state('');
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  const TITLE_FA = 'برچسب ها: دانلود بازی، ماد، فارسی ساز و ابزار به تفکیک موضوع | ریتروهاب';
  const DESC_FA =
    'همهٔ برچسب های ریتروهاب با تعداد مطالب هر کدام: از بازی و ماد تا فارسی ساز و ابزار. هر برچسب یک صفحهٔ خودش دارد و مطالبش را با فیلتر نوع و مرتب سازی نشان می دهد';
  const KEYWORDS_FA = 'برچسب بازی, دانلود بازی, ماد, فارسی ساز, ابزار بازی, موضوع های بازی, ریتروهاب';
  let pageItems = $derived(
    tags.filter((tag) => tag?.slug).map((tag) => ({
      name: String(tag.name ?? ''),
      path: `/tags/${encodeURIComponent(tag.slug)}`
    }))
  );

  let shown = $derived(
    query.trim()
      ? tags.filter((tag) => tag.name.toLowerCase().includes(query.trim().toLowerCase()))
      : tags
  );
</script>

<Seo
  title={locale === 'en' ? 'Tags: every topic in the Ritro directory | Ritro' : TITLE_FA}
  description={locale === 'en' ? 'Every tag in the Ritro directory with how many listings carry it.' : DESC_FA}
  path="/tags"
  keywords={KEYWORDS_FA}
  {locale}
  jsonld={[
    collectionPageLd({ name: TITLE_FA, description: DESC_FA, path: '/tags', items: pageItems, breadcrumb: [{ name: 'برچسب ها', path: '/tags' }] }),
    collectionItemsLd(TITLE_FA, '/tags', pageItems),
    breadcrumbLd([{ name: 'برچسب ها', path: '/tags' }])
  ]}
/>

<section class="page-wrap tags-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / TAGS</span>
    <h1>برچسب ها</h1>
    <p class="lead">هر برچسب یه صفحهٔ خودش رو داره: مطالب همون برچسب، با فیلتر نوع و مرتب سازی. عدد کنار هر برچسب، تعداد مطالبیه که اون برچسب رو دارن.</p>
  </header>

  <div class="tag-search">
    <input type="search" bind:value={query} maxlength="40" placeholder="دنبال یه برچسب بگرد…" aria-label="جست وجوی برچسب" />
    <span class="muted">{fa(shown.length)} برچسب</span>
  </div>

  {#if shown.length}
    <ul class="tag-list">
      {#each shown as tag (tag.id)}
        <li>
          <a class="tag-card" href={`/tags/${encodeURIComponent(tag.slug)}`}>
            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/tag.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
            <span class="name">{tag.name}</span>
            <span class="count">{fa(tag.usage_count)}</span>
          </a>
        </li>
      {/each}
    </ul>
  {:else}
    <div class="empty-state" class:ic-tag={!query.trim()}>
      {query.trim() ? 'برچسبی با این اسم پیدا نشد' : 'هنوز برچسبی نداریم؛ اولین برچسب با انتشار یه مطلب ساخته می شه'}
      <p class="empty-hint">تازه این جایی؟ <a href="/about">صفحهٔ دربارهٔ ریتروهاب</a> می گه این سایت چیه و فایل ها کجان</p>
    </div>
  {/if}
</section>

<style>
  .tags-page{display:grid;gap:var(--s4)}
  .tag-search{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}
  .tag-search input{flex:1 1 220px;max-width:420px}
  .tag-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:var(--s2)}
  .tag-card{display:flex;align-items:center;gap:var(--s2);min-height:44px;padding:0 var(--s3);background:var(--surface-2);color:var(--text);font-size:var(--fs-meta)}
  .tag-card:hover{background:var(--surface-3);color:var(--ink)}
  .tag-card .name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .tag-card .count{color:var(--w-56);font-variant-numeric:tabular-nums}
</style>
