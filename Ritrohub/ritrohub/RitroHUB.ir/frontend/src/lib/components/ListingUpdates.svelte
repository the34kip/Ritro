<script lang="ts">
  /**
   * /downloads/[slug]/updates — the whole update feed of one listing («اخبار و تغییرات»).
   *
   * The detail page draws three entries and expands to five; when a listing has more than
   * five, this page holds the rest, twenty at a time. Steam's shape, kept simple: a date on
   * the side, the version and the headline, the body as plain text with its own line breaks.
   */
    import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_NOINDEX, breadcrumbLd, patchListLd, plainText } from '$lib/seo';
  import { faDate } from '$lib/dates';
  import { abs } from '$lib/seo';
  import { listingPath as pathOf, updatesPath } from '$lib/urls';
  import type { PatchEntry } from '$lib/api';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let listing = $derived(data.listing);
  let patches = $derived<PatchEntry[]>((data.patches ?? []) as PatchEntry[]);
  let total = $derived(Number(data.total ?? patches.length));
  let pageSize = $derived(Number(data.pageSize ?? 20));
  let page = $derived(Number(data.page ?? 1));
  let pages = $derived(Math.max(1, Math.ceil(total / pageSize)));
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  // The page's own address: only the full feed earns one of its own; a listing with five
  // entries or fewer already shows everything on its detail page, so this page points there.
  // Page 2 and later only repeat the same entries in another order: noindex, and canonical
  // back to the first page.
  // Both addresses come from the API: /<slug>/<Kind>/<id> and its /updates.
  let listingPath = $derived(pathOf(listing));
  let updatesPathHere = $derived(updatesPath(listing));
  let listingUrl = $derived(abs(listingPath));
  let hasOwnContent = $derived(total > 5);
  let canonicalPath = $derived(hasOwnContent ? updatesPathHere : listingPath);
  let robots = $derived(page > 1 || !hasOwnContent ? ROBOTS_NOINDEX : '');
  let headTitle = $derived(`اخبار و تغییرات ${listing.title} | نسخه ها و تاریخ ها | ریتروهاب`);
  let headDescription = $derived(
    plainText(`همهٔ نسخه ها و تغییر های ${listing.title}${listing.publisher ? ` از ${listing.publisher}` : ''}، تازه ترین اول؛ ${Number(total || 0)} تغییر ثبت شده.`, 180)
  );
  const href = (target: number) => `${updatesPathHere}${target > 1 ? `?page=${target}` : ''}`;
  const date = (value: string | null) => faDate(value, { day: 'numeric', month: 'long', year: 'numeric' });
</script>

<Seo
  title={headTitle}
  description={headDescription}
  path={canonicalPath}
  robots={robots}
  {locale}
  jsonld={[
    patchListLd(patches, { name: `تغییرات ${listing.title}`, listing_url: listingUrl }),
    breadcrumbLd([
      { name: 'دانلود ها', path: '/downloads' },
      { name: listing.title, path: listingPath },
      { name: 'اخبار و تغییرات', path: updatesPathHere }
    ])
  ]}
/>

<section class="page-wrap updates-page">
  <a class="back" href={listingPath}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/arrow-right.png" width="15" height="15" alt="" aria-hidden="true" style="image-rendering:pixelated" />صفحهٔ {listing.title}</a>

  <header class="head">
    <span class="eyebrow">RITRO / CHANGELOG</span>
    <h1><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/history.png" width="22" height="22" alt="" aria-hidden="true" style="image-rendering:pixelated" />اخبار و تغییرات</h1>
    <p class="muted">{listing.title}{#if listing.publisher} · <bdi dir="auto">{listing.publisher}</bdi>{/if} · {fa(total)} تغییر</p>
  </header>

  {#if patches.length}
    <ol class="feed">
      {#each patches as entry (entry.id)}
        <li>
          <span class="feed-date">{date(entry.shown_at)}</span>
          <div class="feed-item">
            <h2>
              {#if entry.version}<span class="feed-version">{entry.version}</span>{/if}
              {entry.title}
            </h2>
            {#if entry.body}<p class="feed-text">{entry.body}</p>{/if}
          </div>
        </li>
      {/each}
    </ol>

    {#if pages > 1}
      <nav class="pager" aria-label="صفحه های تغییرات">
        {#if page > 1}<a class="btn secondary" href={href(page - 1)}>جدیدتر</a>{/if}
        <span class="muted small">صفحهٔ {fa(page)} از {fa(pages)}</span>
        {#if page < pages}<a class="btn secondary" href={href(page + 1)}>قدیمی تر</a>{/if}
      </nav>
    {/if}
  {:else}
    <div class="empty-state">
      <p>هنوز تغییری برای این مطلب ثبت نشده</p>
    </div>
  {/if}
</section>

<style>
.updates-page{max-width: 820px;padding-top: 30px;padding-bottom: 70px}
.back{display: inline-flex;align-items: center;gap: 6px;font-size:var(--fs-cap);color: var(--w-56);margin-bottom: 14px}
.head h1{display: flex;align-items: center;gap: 9px;font-family: 'Ritro Klavika','Ritro Estedad',sans-serif;font-size:var(--fs-h1);margin: 8px 0 6px}
.head p{font-size:var(--fs-cap);margin: 0 0 20px;line-height:var(--lh-body)}
.feed{list-style: none;margin: 0;padding: 0;display: grid;gap: 0}
.feed li{display: grid;grid-template-columns: 120px minmax(0,1fr);gap: 16px;padding: 14px 0;border-top:0}
.feed-date{font-size:var(--fs-cap);color: var(--w-38);padding-top: 3px;font-variant-numeric: tabular-nums;line-height: 1.8}
.feed-item h2{font-size:var(--fs-meta);margin: 0 0 6px;line-height:var(--lh-body);display: flex;gap: 8px;flex-wrap: wrap;align-items: baseline;font-weight: 700}
.feed-version{font-size:var(--fs-cap);color: var(--ink);background: var(--w-16);border-radius:0;padding: 1px 8px;white-space: nowrap;unicode-bidi: plaintext}
.feed-text{margin: 0;font-size:var(--fs-cap);line-height:var(--lh-body);color: var(--w-72);white-space: pre-line}
.pager{display: flex;align-items: center;gap: 12px;justify-content: space-between;margin-top: 18px}
.small{font-size:var(--fs-cap)}
.empty-state{display: grid;justify-items: center;gap: 12px;padding: 34px 18px;border:0;border-radius:0;font-size:var(--fs-cap);color: var(--w-56);text-align: center}
.empty-state p{margin: 0}
@media (hover:none) and (pointer:coarse){.feed li{grid-template-columns: 1fr;gap: 4px}.pager{flex-wrap:wrap}.head h1{flex-wrap:wrap}.updates-page{padding-top:22px;padding-bottom:48px}}
</style>
