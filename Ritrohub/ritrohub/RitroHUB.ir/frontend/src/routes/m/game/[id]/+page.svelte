<script lang="ts">
  /**
   * /m/game/[id] — one game page, laid out after the Steam mobile store app page:
   * full-bleed hero art, title, developer/publisher/release rows, summary, horizontal
   * screenshot gallery and a similar-games shelf. No tag chips, no download button:
   * the phone shows the page and never offers game files.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Listing = {
    id: number; slug?: string; url?: string; title: string; kind?: string; kind_label?: string;
    summary?: string; description?: string; body?: string; publisher?: string;
    company?: { name?: string } | null; version?: string; file_size_label?: string;
    images?: string[]; cover?: string; steam_appid?: number;
    related_games?: any[]; similar?: any[];
  };
  type SteamInfo = { appid?: number; developers?: string[]; publishers?: string[]; release_date?: string; coming_soon?: boolean } | null;
  type LibGame = { id: number; title: string; cover?: string; version?: string; source?: string; steam_appid?: number; slug?: string };

  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let paramId = $derived(String((page.params as any)?.id || ''));
  let listing = $state<Listing | null>(null);
  let steam = $state<SteamInfo>(null);
  let libGame = $state<LibGame | null>(null);
  let loading = $state(true);
  let error = $state('');
  let expanded = $state(false);

  function isScreenshot(url: string): boolean {
    return !!url && !/library_600x900|\/header\.jpg|\/logo\.(png|jpg)/i.test(url);
  }
  function shotsOf(l: Listing): string[] {
    return (l.images || []).filter(isScreenshot).slice(0, 8);
  }
  function heroOf(l: Listing, s: SteamInfo): string {
    const appid = Number(s?.appid || l.steam_appid || 0);
    if (appid > 0) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${appid}/header.jpg`;
    const shots = shotsOf(l);
    return shots[0] || l.cover || '';
  }
  function libHero(g: LibGame): string {
    const appid = Number(g?.steam_appid || 0);
    if (appid > 0) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${appid}/header.jpg`;
    return g?.cover || '';
  }
  function heroFallback(event: Event): void {
    const img = event.currentTarget as HTMLImageElement;
    const fb = (listing && (shotsOf(listing)[0] || listing.cover)) || libGame?.cover || '';
    if (fb && img.getAttribute('src') !== fb) img.src = fb;
  }

  const devText = $derived(steam?.developers?.length ? steam.developers.join('، ') : (listing?.company?.name || ''));
  const pubText = $derived(steam?.publishers?.length ? steam.publishers.join('، ') : (listing?.publisher || ''));
  const releaseText = $derived(steam?.release_date ? (steam.coming_soon ? 'به زودی' : steam.release_date) : '');
  const paragraphs = $derived.by(() => {
    const raw = String(listing?.body || listing?.description || '').trim();
    if (!raw) return [] as string[];
    return raw.split(/\n{2,}|\r\n\r\n/).map((p) => p.trim()).filter(Boolean);
  });
  const similar = $derived.by(() => {
    const list = [...((listing?.related_games || []) as any[]), ...((listing?.similar || []) as any[])];
    const seen = new Set<number>();
    const out: any[] = [];
    for (const it of list) {
      if (!it || !it.id || seen.has(Number(it.id))) continue;
      seen.add(Number(it.id));
      out.push(it);
      if (out.length >= 12) break;
    }
    return out;
  });

  onMount(async () => {
    if (!paramId) { loading = false; error = 'این بازی پیدا نشد.'; return; }
    try {
      const res = await api<any>(`/api/listings/${encodeURIComponent(paramId)}`);
      listing = res?.listing || null;
      steam = res?.steam || listing?.steam || null;
      if (!listing) throw new Error('missing');
    } catch {
      listing = null; steam = null;
      if (currentUser) {
        try {
          const lib = await api<{ items: LibGame[] }>('/api/launcher/library');
          const raw = decodeURIComponent(paramId);
          libGame = (lib.items || []).find((g) => String(g.id) === raw || (g.slug && g.slug === raw) || (g.steam_appid && String(g.steam_appid) === raw)) || null;
        } catch { libGame = null; }
      }
      if (!libGame) error = 'این بازی پیدا نشد یا هنوز در سایت منتشر نشده.';
    } finally {
      loading = false;
    }
  });
</script>

{#if loading}
  <div class="m-hero-skeleton"></div>
  <p class="m-muted" style="padding:14px 14px 0">در حال خواندن صفحه بازی...</p>
{:else if listing}
  <div class="m-game-hero">
    {#if heroOf(listing, steam)}
      <img src={heroOf(listing, steam)} alt={listing.title} onerror={heroFallback} />
    {:else}
      <img class="px" src="/assets/icons/pixel/gamepad.png" width="64" height="64" alt="" />
    {/if}
  </div>

  <div class="m-game-body">
    <h1 class="m-game-title">{listing.title}</h1>
    {#if listing.summary}<p class="m-prose">{listing.summary}</p>{/if}
    <dl class="m-kv">
      {#if devText}<dt>سازنده</dt><dd>{devText}</dd>{/if}
      {#if pubText}<dt>ناشر</dt><dd>{pubText}</dd>{/if}
      {#if releaseText}<dt>انتشار</dt><dd><bdi dir="ltr">{releaseText}</bdi></dd>{/if}
      {#if listing.version}<dt>نسخه</dt><dd><bdi dir="ltr">{listing.version}</bdi></dd>{/if}
      {#if listing.file_size_label}<dt>حجم</dt><dd><bdi dir="ltr">{listing.file_size_label}</bdi></dd>{/if}
    </dl>
  </div>

  {#if shotsOf(listing).length}
    <section class="m-section" style="padding-top:4px">
      <div class="m-section-head"><h2 class="m-section-title">تصاویر</h2></div>
      <div class="m-gallery">
        {#each shotsOf(listing) as shot, si (shot + ':' + si)}
          <span class="m-shot"><img src={shot} alt={listing.title} loading="lazy" decoding="async" /></span>
        {/each}
      </div>
    </section>
  {/if}

  {#if paragraphs.length}
    <section class="m-section">
      <div class="m-section-head"><h2 class="m-section-title">درباره بازی</h2></div>
      <div style="padding:0 14px;display:grid;gap:10px">
        {#each (expanded ? paragraphs : paragraphs.slice(0, 2)) as para, pi (pi)}
          <p class="m-prose">{para}</p>
        {/each}
        {#if paragraphs.length > 2}
          <button class="m-link-more" type="button" onclick={() => (expanded = !expanded)}>
            {expanded ? 'کمتر' : 'توضیحات بیشتر'}
          </button>
        {/if}
      </div>
    </section>
  {/if}

  {#if similar.length}
    <section class="m-section">
      <div class="m-section-head"><h2 class="m-section-title">بازی های مشابه</h2></div>
      <div class="m-shelf">
        {#each similar as it, si (it.id + ':' + si)}
          <a class="m-tile" href={`/m/game/${it.id}`}>
            <div class="m-tile-art">
              {#if it.cover}
                <img src={it.cover} alt={it.title} loading="lazy" decoding="async" />
              {:else}
                <img class="m-tile-fallback" src="/assets/icons/pixel/gamepad.png" width="38" height="38" alt="" />
              {/if}
            </div>
            <div class="m-tile-name">{it.title}</div>
          </a>
        {/each}
      </div>
    </section>
  {/if}

  <div class="m-sec">
    {#if listing.url}<a class="m-btn ghost" href={listing.url}>صفحه کامل در سایت</a>{/if}
    <p class="m-muted" style="text-align:center">نسخه موبایل فایل بازی را دانلود نمی کند؛ بازی را روی گوشی خودت نصب می کنی.</p>
  </div>
{:else if libGame}
  <div class="m-game-hero">
    {#if libHero(libGame)}
      <img src={libHero(libGame)} alt={libGame.title} onerror={heroFallback} />
    {:else}
      <img class="px" src="/assets/icons/pixel/gamepad.png" width="64" height="64" alt="" />
    {/if}
  </div>
  <div class="m-game-body">
    <h1 class="m-game-title">{libGame.title}</h1>
    <dl class="m-kv">
      <dt>وضعیت</dt><dd>در کتابخانه حسابت ثبت شده</dd>
      {#if libGame.version}<dt>نسخه</dt><dd><bdi dir="ltr">{libGame.version}</bdi></dd>{/if}
    </dl>
  </div>
  <div class="m-sec">
    <a class="m-btn ghost" href="/m/games">بازگشت به کتابخانه</a>
  </div>
{:else}
  <section class="m-header">
    <h1 class="m-h1">بازی پیدا نشد</h1>
    <p class="m-sub">{error}</p>
  </section>
  <div class="m-sec">
    <a class="m-btn ghost" href="/m">بازگشت به خانه</a>
  </div>
{/if}
