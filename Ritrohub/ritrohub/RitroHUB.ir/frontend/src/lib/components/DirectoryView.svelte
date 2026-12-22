<script lang="ts">
  /**
   * Release 104: one directory view for /downloads, search results (?q=), the old kind
   * pages (?kind=), a company filter (?company=) and a tag page (/tags/<slug>).
   *
   * One filter bar: the search field, the sort select and a «فیلترها» button that opens
   * the second row of kind, source and tag chips. A result count line, then the ListRow
   * grid, then the closing note about hosting. No second catalogue theme anywhere.
   */
  import SteamList from '$lib/components/SteamList.svelte';
  import EmptySearch from '$lib/components/EmptySearch.svelte';
  import { initialFor } from '$lib/placeholders';
  import type { RowItem } from '$lib/components/ListRow.svelte';
  import type { AdSlot } from '$lib/ads';
  import { onMount } from 'svelte';
  import { getRecentSearches, rememberSearch, clearRecentSearches, normalizeQuery } from '$lib/recent';

  type SourceRow = { source_site: string; count: number };
  type TagRow = { tag?: string; name?: string; slug?: string; count?: number };
  type CompanyRow = { slug: string; name: string; logo?: string };

  let {
    eyebrow = 'RITRO / DOWNLOADS',
    title = '',
    description = '',
    basePath = '/downloads',
    action = '',
    q = '',
    kind = '',
    source = '',
    tag = '',
    company = '',
    platform = 'win',
    year_from = '',
    year_to = '',
    min_rating = '',
    size_min = '',
    size_max = '',
    sort = 'newest',
    focus = false,
    lockedTag = '',
    items = [] as RowItem[],
    total = 0,
    sources = [] as SourceRow[],
    topTags = [] as TagRow[],
    companies = [] as CompanyRow[],
    signedIn = false,
    saved = {} as Record<string, boolean>,
    onToggle = null as ((slug: string) => void) | null,
    downloadHref = null as ((item: RowItem) => string) | null,
    onDownload = null as ((item: RowItem) => void) | null,
    ads = [] as AdSlot[],
    locale = 'fa'
  } = $props();

  let filtersOpen = $state(false);
  // Release 116: recent searches in this browser and a tidied query (Arabic yeh/kaf,
  // half-space) before it is sent to the API.
  let searchText = $state(q);
  let recentSearches = $state<string[]>([]);
  onMount(() => {
    recentSearches = getRecentSearches();
    if (q && q.trim().length >= 2) {
      rememberSearch(q);
      recentSearches = getRecentSearches();
    }
  });
  function saveSearch() {
    const clean = normalizeQuery(searchText);
    searchText = clean;
    rememberSearch(clean);
    recentSearches = getRecentSearches();
  }
  function clearSearches() {
    clearRecentSearches();
    recentSearches = [];
  }
  $effect(() => {
    // any active filter keeps the second row open so the visitor can see what is applied
    if (kind || source || tag || company || year_from || year_to || min_rating || size_min || size_max || (platform && platform !== 'win')) filtersOpen = true;
  });

  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  const formAction = $derived(action || basePath);

  const kindOptions: [string, string][] = [
    ['game', 'بازی‌ها'],
    ['mod', 'مود‌ها'],
    ['localization', 'فارسی‌سازها'],
    ['tool', 'ابزارها'],
    ['featured', 'پیشنهادی']
  ];

  /** Build a link to this view with the given overrides, keeping the other filters. */
  function hrefWith(overrides: Record<string, string>): string {
    const params = new URLSearchParams();
    const state: Record<string, string> = {
      q, kind, source, tag: lockedTag || tag, company, sort,
      platform: platform === 'win' ? '' : platform,
      year_from, year_to, min_rating, size_min, size_max
    };
    const merged = { ...state, ...overrides };
    for (const [key, value] of Object.entries(merged)) {
      if (!value) continue;
      if (key === 'sort' && value === 'newest') continue;
      if (key === 'platform' && value === 'win') continue;
      if (key === 'tag' && lockedTag) continue;
      params.set(key, value);
    }
    const qs = params.toString();
    return basePath + (qs ? `?${qs}` : '');
  }

  let heading = $derived(
    q
      ? (locale === 'en' ? `Results for «${q}»` : `نتایج برای «${q}»`)
      : title
  );

  let activeChips = $derived.by(() => {
    const out: { label: string; href: string }[] = [];
    if (kind) {
      const found = kindOptions.find(([value]) => value === kind);
      out.push({ label: found ? found[1] : kind, href: hrefWith({ kind: '' }) });
    }
    if (source) out.push({ label: source, href: hrefWith({ source: '' }) });
    if (tag && !lockedTag) out.push({ label: tag, href: hrefWith({ tag: '' }) });
    if (company) {
      const found = companies.find((row) => row.slug === company);
      out.push({ label: found ? found.name : company, href: hrefWith({ company: '' }) });
    }
    if (platform && platform !== 'win') out.push({ label: platform, href: hrefWith({ platform: 'win' }) });
    if (year_from || year_to) {
      out.push({
        label: `${locale === 'en' ? 'Year' : 'سال'} ${year_from ? fa(Number(year_from)) : '…'} - ${year_to ? fa(Number(year_to)) : '…'}`,
        href: hrefWith({ year_from: '', year_to: '' })
      });
    }
    if (min_rating) out.push({ label: `${locale === 'en' ? 'Rating' : 'امتیاز'} ${fa(Number(min_rating))}+`, href: hrefWith({ min_rating: '' }) });
    if (size_min || size_max) {
      out.push({
        label: `${locale === 'en' ? 'Size' : 'حجم'} ${size_min || '0'} - ${size_max || '∞'} MB`,
        href: hrefWith({ size_min: '', size_max: '' })
      });
    }
    return out;
  });

  let tagOptions = $derived(
    (topTags ?? [])
      .map((row) => ({
        label: String(row.tag ?? row.name ?? row.slug ?? ''),
        slug: String(row.slug ?? ''),
        count: Number(row.count ?? 0)
      }))
      .filter((row) => row.label && row.count > 0)
      .slice(0, 12)
  );
</script>

<section class="page-wrap directory-page">
  <header class="page-head">
    <span class="eyebrow">{eyebrow}</span>
    <h1>{heading}</h1>
    {#if description}<p class="lead">{description}</p>{/if}
  </header>

  <form class="filter-bar" method="GET" action={formAction} role="search" onsubmit={saveSearch}>
    <input class="filter-q" type="search" name="q" bind:value={searchText} maxlength="80" list="dir-suggest" autofocus={focus}
           placeholder={locale === 'en' ? 'Search title, source or description' : 'دنبال عنوان، منبع یا توضیح بگرد'}
           aria-label={locale === 'en' ? 'Search downloads' : 'جست‌وجو تو دانلود‌ها'} />
    <select name="sort" aria-label={locale === 'en' ? 'Sort' : 'ترتیب'}>
      <option value="newest" selected={sort === 'newest'}>{locale === 'en' ? 'Newest' : 'تازه‌ترین'}</option>
      <option value="rating" selected={sort === 'rating'}>{locale === 'en' ? 'Best rated' : 'بالاترین امتیاز'}</option>
      <option value="popular" selected={sort === 'popular'}>{locale === 'en' ? 'Most downloaded' : 'پربازدیدترین'}</option>
      <option value="title" selected={sort === 'title'}>{locale === 'en' ? 'Title' : 'عنوان'}</option>
      <option value="oldest" selected={sort === 'oldest'}>{locale === 'en' ? 'Oldest' : 'قدیمی‌ترین'}</option>
      <option value="updated" selected={sort === 'updated'}>{locale === 'en' ? 'Recently updated' : 'تازه به‌روز شده'}</option>
      <option value="downloads" selected={sort === 'downloads'}>{locale === 'en' ? 'Most downloaded' : 'پردانلودترین'}</option>
    </select>
    {#if kind}<input type="hidden" name="kind" value={kind} />{/if}
    {#if source}<input type="hidden" name="source" value={source} />{/if}
    {#if tag}<input type="hidden" name="tag" value={tag} />{/if}
    {#if company}<input type="hidden" name="company" value={company} />{/if}
    {#if platform && platform !== 'win'}<input type="hidden" name="platform" value={platform} />{/if}
    {#if year_from}<input type="hidden" name="year_from" value={year_from} />{/if}
    {#if year_to}<input type="hidden" name="year_to" value={year_to} />{/if}
    {#if min_rating}<input type="hidden" name="min_rating" value={min_rating} />{/if}
    {#if size_min}<input type="hidden" name="size_min" value={size_min} />{/if}
    {#if size_max}<input type="hidden" name="size_max" value={size_max} />{/if}
    <button class="btn" type="submit">{locale === 'en' ? 'Search' : 'جست‌وجو'}</button>
    <button class="btn secondary filter-toggle" type="button" aria-expanded={filtersOpen} aria-controls="directory-filters"
            onclick={() => (filtersOpen = !filtersOpen)}>
      {locale === 'en' ? 'Filters' : 'فیلترها'}
    </button>
    <a class="btn secondary" href="/random">{locale === 'en' ? 'Random' : 'شانسی'}</a>
  </form>

  <datalist id="dir-suggest">
    {#each (topTags ?? []).filter((row) => Number(row.count ?? 0) > 0).slice(0, 12) as row}
      <option value={String(row.tag ?? row.name ?? '')}></option>
    {/each}
    {#each companies.slice(0, 18) as row}
      <option value={row.name}></option>
    {/each}
  </datalist>

  {#if recentSearches.length && !q}
    <div class="recent-searches" aria-label={locale === 'en' ? 'Recent searches' : 'جستجوهای اخیر'}>
      <span class="eyebrow">{locale === 'en' ? 'Your recent searches' : 'جستجوهای اخیر تو'}</span>
      {#each recentSearches as term (term)}
        <a class="chip" href={hrefWith({ q: term })}>{term}</a>
      {/each}
      <button class="chip" type="button" onclick={clearSearches}>{locale === 'en' ? 'Clear' : 'پاک کردن'}</button>
    </div>
  {/if}

  {#if filtersOpen}
    <div class="directory-filters" id="directory-filters">
      <form class="advanced-filters" method="GET" action={formAction}>
        {#if q}<input type="hidden" name="q" value={q} />{/if}
        {#if kind}<input type="hidden" name="kind" value={kind} />{/if}
        {#if source}<input type="hidden" name="source" value={source} />{/if}
        {#if tag}<input type="hidden" name="tag" value={tag} />{/if}
        {#if company}<input type="hidden" name="company" value={company} />{/if}
        {#if sort && sort !== 'newest'}<input type="hidden" name="sort" value={sort} />{/if}
        <label class="af-field">
          <span>{locale === 'en' ? 'Platform' : 'پلتفرم'}</span>
          <select name="platform" aria-label={locale === 'en' ? 'Platform' : 'پلتفرم'}>
            <option value="win" selected={platform === 'win' || !platform}>{locale === 'en' ? 'Windows' : 'ویندوز'}</option>
          </select>
        </label>
        <label class="af-field">
          <span>{locale === 'en' ? 'Year from' : 'سال انتشار از'}</span>
          <input type="number" name="year_from" min="1990" max="2100" inputmode="numeric" value={year_from} placeholder="۱۹۹۰" />
        </label>
        <label class="af-field">
          <span>{locale === 'en' ? 'Year to' : 'تا سال'}</span>
          <input type="number" name="year_to" min="1990" max="2100" inputmode="numeric" value={year_to} placeholder="۲۰۲۶" />
        </label>
        <label class="af-field">
          <span>{locale === 'en' ? 'Min rating' : 'حداقل امتیاز'}</span>
          <select name="min_rating" aria-label={locale === 'en' ? 'Minimum rating' : 'حداقل امتیاز'}>
            <option value="" selected={!min_rating}>{locale === 'en' ? 'Any' : 'هر امتیازی'}</option>
            <option value="3" selected={min_rating === '3'}>۳ و بالاتر</option>
            <option value="4" selected={min_rating === '4'}>۴ و بالاتر</option>
            <option value="4.5" selected={min_rating === '4.5'}>۴.۵ و بالاتر</option>
          </select>
        </label>
        <label class="af-field">
          <span>{locale === 'en' ? 'Size from (MB)' : 'حجم از (مگابایت)'}</span>
          <input type="number" name="size_min" min="0" step="0.1" inputmode="decimal" value={size_min} placeholder="۰" />
        </label>
        <label class="af-field">
          <span>{locale === 'en' ? 'Size to (MB)' : 'تا حجم (مگابایت)'}</span>
          <input type="number" name="size_max" min="0" step="0.1" inputmode="decimal" value={size_max} placeholder="∞" />
        </label>
        <div class="af-actions">
          <button class="btn" type="submit">{locale === 'en' ? 'Apply filters' : 'اعمال فیلترها'}</button>
          <a class="btn secondary" href={hrefWith({ platform: 'win', year_from: '', year_to: '', min_rating: '', size_min: '', size_max: '' })}>
            {locale === 'en' ? 'Clear' : 'پاک کردن'}
          </a>
        </div>
      </form>
      <div class="kind-row" aria-label={locale === 'en' ? 'Kind' : 'نوع'}>
        <a class="chip" class:active={!kind} href={hrefWith({ kind: '' })}>{locale === 'en' ? 'All' : 'همه'}</a>
        {#each kindOptions as [value, label]}
          <a class="chip" class:active={kind === value} href={hrefWith({ kind: value })}>{label}</a>
        {/each}
      </div>
      {#if sources.length && !lockedTag}
        <div class="source-row" aria-label={locale === 'en' ? 'Sources' : 'منابع'}>
          <a class="chip" class:active={!source} href={hrefWith({ source: '' })}>{locale === 'en' ? 'All sources' : 'همهٔ منابع'}</a>
          {#each sources as item (item.source_site)}
            <a class="chip" class:active={source === item.source_site} href={hrefWith({ source: item.source_site })}>
              <bdi dir="auto">{item.source_site}</bdi> <small>{fa(item.count)}</small>
            </a>
          {/each}
        </div>
      {/if}
      {#if companies.length && !lockedTag}
        <div class="tag-row" aria-label={locale === 'en' ? 'Companies' : 'شرکت‌ها'}>
          <a class="chip" class:active={!company} href={hrefWith({ company: '' })}>{locale === 'en' ? 'All companies' : 'همهٔ شرکت‌ها'}</a>
          {#each companies.slice(0, 18) as row (row.slug)}
            <a class="chip" class:active={company === row.slug} href={hrefWith({ company: row.slug })}>
              {#if row.logo}
                <img class="chip-logo" src={row.logo} alt="" width="16" height="16" loading="lazy" decoding="async" />
              {:else}
                <span class="chip-letter" aria-hidden="true">{initialFor(row.name)}</span>
              {/if}
              <bdi dir="auto">{row.name}</bdi>
            </a>
          {/each}
        </div>
      {/if}
      {#if tagOptions.length && !lockedTag}
        <div class="tag-row" aria-label={locale === 'en' ? 'Tags' : 'برچسب‌ها'}>
          {#each tagOptions as row (row.label)}
            <a class="chip" class:active={tag === row.label} href={hrefWith({ tag: row.label })}>{row.label}<small>{fa(row.count)}</small></a>
          {/each}
        </div>
      {/if}
    </div>
  {/if}

  {#if activeChips.length}
    <div class="active-filters">
      {#each activeChips as chip (chip.label)}
        <a class="chip active" href={chip.href} title={locale === 'en' ? 'Remove filter' : 'فیلتر را بردار'}>{chip.label} ×</a>
      {/each}
    </div>
  {/if}

  <p class="muted result-count">{fa(total)} {locale === 'en' ? 'approved links' : 'لینک تأییدشده'}{#if q} · {locale === 'en' ? 'for' : 'برای'} «{q}»{/if}</p>

  {#if items.length}
    <SteamList {items} {locale} {signedIn} {ads} {saved} {onToggle} {downloadHref} {onDownload} />
  {:else}
    <EmptySearch {locale} q={q} kind={kind}
      tags={(topTags ?? []).map((row) => ({ label: String(row.tag ?? row.name ?? ''), slug: row.slug, count: row.count }))} />
  {/if}

  <aside class="notice directory-note">
    {locale === 'en'
      ? 'Mods and localizations download from Ritro itself; games still open on their original source site.'
      : 'فارسی‌ساز و مود از سرور دانلود خود ریتروهاب می‌آد؛ بازی‌ها هنوز دانلودشون روی سایت منبع باز می‌شه'}
  </aside>
</section>

<style>
  .filter-bar{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-bottom:var(--s3)}
  .filter-q{flex:1 1 260px;max-width:640px}
  .filter-bar select{width:auto;min-width:132px}
  .directory-filters{display:grid;gap:var(--s2);margin-bottom:var(--s3)}
  .active-filters{display:flex;flex-wrap:wrap;gap:var(--s2);margin-bottom:var(--s3)}
  .recent-searches{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s1);margin-bottom:var(--s3)}
  .result-count{font-size:var(--fs-cap);margin:0 0 var(--s3)}
  .chip-logo{height:16px;width:auto;max-width:28px;object-fit:contain;vertical-align:middle}
  .chip-letter{display:inline-grid;place-items:center;width:16px;height:16px;background:var(--bone);color:var(--ink);font-weight:800;font-size:10px;line-height:1;vertical-align:middle}
  .directory-note{margin-top:var(--s5)}
  .advanced-filters{display:flex;flex-wrap:wrap;align-items:flex-end;gap:var(--s2);padding:var(--s3);background:var(--surface-2)}
  .af-field{display:grid;gap:4px;min-width:120px;flex:1 1 130px;font-size:var(--fs-cap);color:var(--w-56)}
  .af-field input,.af-field select{width:100%;min-height:var(--tap);color:var(--ink);padding:0 8px}
  .af-actions{display:flex;gap:var(--s2);align-items:center}
  @media (hover:none) and (pointer:coarse){
    .filter-bar{display:grid;grid-template-columns:1fr auto;gap:var(--s2)}
    .filter-q{grid-column:1/-1;max-width:none}
    .filter-bar select{min-width:0}
    .filter-toggle{grid-column:auto}
  }
</style>
