<script lang="ts">
  /**
   * The empty state of a search or a category (release 48): the pixel magnifier, one line
   * saying nothing matched, 4–6 suggested chips (the other kinds plus the top tags), a
   * «همهٔ دانلودها» button and the compact start-here steps. Shown wherever a list came back
   * empty — /downloads, /search, the kind pages and a tag page — so a visitor always has a
   * next step instead of a dead end.
   */
  import StartHere from '$lib/components/StartHere.svelte';

  type TagChip = { label: string; slug?: string; count?: number };

  let {
    locale = 'fa',
    q = '',
    kind = '',
    tags = [],
    limit = 6,
    resetHref = '',
    resetLabel = ''
  }: {
    locale?: 'fa' | 'en'; q?: string; kind?: string; tags?: TagChip[]; limit?: number;
    resetHref?: string; resetLabel?: string;
  } = $props();

  const KINDS_FA: [string, string][] = [
    ['game', 'بازی ها'], ['mod', 'مود ها'], ['localization', 'فارسی سازها'], ['tool', 'ابزارها']
  ];
  const KINDS_EN: [string, string][] = [
    ['game', 'Games'], ['mod', 'Mods'], ['localization', 'Localizations'], ['tool', 'Tools']
  ];

  let heading = $derived(
    q
      ? (locale === 'en' ? `Nothing matched “${q}”` : `چیزی با «${q}» پیدا نشد`)
      : (locale === 'en' ? 'Nothing published here yet' : 'هنوز چیزی این جا منتشر نشده')
  );
  let sub = $derived(
    q
      ? (locale === 'en' ? 'Try another word, or start from one of these' : 'یه عبارت دیگه رو امتحان کن یا از این ها شروع کن')
      : (locale === 'en' ? 'Pick a category or a tag, or see every download' : 'یه دسته یا برچسب رو انتخاب کن یا همهٔ دانلودها رو ببین')
  );

  // Up to six chips: the other kinds first, then the top tags to fill the row.
  let chips = $derived.by(() => {
    const out: { label: string; href: string }[] = [];
    const kinds = locale === 'en' ? KINDS_EN : KINDS_FA;
    for (const [value, label] of kinds) {
      if (value === kind) continue;
      out.push({ label, href: `/downloads?kind=${value}` });
      if (out.length >= limit) return out;
    }
    for (const tag of tags ?? []) {
      const label = String(tag?.label ?? '').trim();
      if (!label) continue;
      const href = tag.slug ? `/tags/${encodeURIComponent(tag.slug)}` : `/downloads?tag=${encodeURIComponent(label)}`;
      if (out.some((chip) => chip.href === href)) continue;
      out.push({ label, href });
      if (out.length >= limit) break;
    }
    return out;
  });
</script>

<div class="empty-search">
  <img decoding="async" class="empty-px" src="/assets/icons/pixel/search.png" alt="" aria-hidden="true" loading="lazy" />
  <p class="empty-title">{heading}</p>
  <p class="empty-sub">{sub}</p>
  {#if chips.length}
    <nav class="empty-chips" aria-label={locale === 'en' ? 'Suggested' : 'پیشنهادها'}>
      {#each chips as chip (chip.href)}
        <a class="chip" href={chip.href}><bdi dir="auto">{chip.label}</bdi></a>
      {/each}
    </nav>
  {/if}
  <a class="btn empty-all" href="/downloads">{locale === 'en' ? 'All downloads' : 'همهٔ دانلودها'}</a>
  {#if resetHref && resetLabel}
    <a class="empty-reset" href={resetHref}>{resetLabel}</a>
  {/if}
  <StartHere compact {locale} />
</div>

<style>
  .empty-search{
    display:grid;justify-items:center;gap:8px;text-align:center;
    border:0;border-radius:0;
    background-color:var(--surface-3);        padding:var(--s5) var(--s4);
  }
  .empty-search :global(.empty-px){margin:0 0 4px}
  .empty-title{margin:0;font-family:var(--face-display);font-size:var(--fs-h3);font-weight:800;line-height:1.5;color:var(--ink);max-width:52ch}
  .empty-sub{margin:0;font-size:var(--fs-cap);line-height:1.8;color:var(--w-56);max-width:56ch}
  .empty-chips{display:flex;flex-wrap:wrap;justify-content:center;gap:8px;margin-top:6px;max-width:680px}
  .empty-chips .chip{border-radius:0;min-height:34px;display:inline-flex;align-items:center}
  .empty-all{margin-top:6px}
  .empty-reset{font-size:var(--fs-cap);color:var(--w-72);border-bottom:0;min-height:32px;display:inline-flex;align-items:center}
  .empty-reset:hover{color:var(--ink)}
  .empty-search :global(.start-here.is-compact){width:100%;max-width:680px;text-align:start;margin-top:var(--s3)}
  @media (hover:none) and (pointer:coarse){
    .empty-search{padding:22px 14px}
    .empty-title{font-size:var(--fs-h3)}
    .empty-sub{font-size:var(--fs-meta)}
    .empty-chips .chip{border-radius:0;min-height:42px;font-size:var(--fs-meta)}
    .empty-all{min-height:48px;width:100%;max-width:340px}
  }
</style>
