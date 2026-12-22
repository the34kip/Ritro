<script lang="ts">
  /**
   * Release 106: the homepage row card is the portrait 2:3 tile: the cover fills a 2:3
   * tile on the black ground, the title sits under it, then a clean meta line with the
   * size, the download count and the save button. Square corners, the site accent; hover
   * is only the grow-rotate motion on hover-capable devices, no shadow, no rounding.
   *
   * 22 Dec (owner 21:11 + 21:16): the cover is placed absolutely inside its 2:3 frame
   * with object-fit: cover, so a cover never grows its frame or pushes a neighbour; the
   * rating star moved INSIDE the card cover (corner plate, bigger); only mod covers keep
   * the big white «مود» word.
   *
   * Steam-like hover trailer (owner 20:58): if the cursor rests on a card for more than 5
   * seconds and the listing has a Steam App ID (or an explicit trailer_url), the cover is
   * replaced by the Steam microtrailer, muted and looped.
   *
   * Steam-style hover info card (owner 21:01): while the pointer is on the card a matte panel
   * sits on its bottom edge with the summary and the friends-who-have-it row.
   */
  import SaveButton from '$lib/components/SaveButton.svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle, normalizeSize } from '$lib/display';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';
  import { cardArt } from '$lib/cardArt';

  let {
    card,
    index = 0,
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    locale = 'fa',
    overlay = ''
  }: {
    card: FeedCard;
    index?: number;
    saved?: Record<string, boolean>;
    signedIn?: boolean;
    onToggle?: ((slug: string) => void) | null;
    locale?: 'fa' | 'en';
    overlay?: string;
  } = $props();

  type Friend = { name?: string; display_name?: string; username?: string; avatar?: string; public_id?: string };

  let broken = $state(false);
  let hovered = $state(false);
  let href = $derived(listingPath(card));
  let art = $derived(cardArt(card, locale));
  let coverOk = $derived(Boolean(art.image) && !broken);
  let overlayLabel = $derived(art.overlay ? art.label : '');
  let adultHidden = $derived(adultBlurred(card.is_adult, art.image || card.cover));
  let isSaved = $derived(saved[card.slug ?? ''] ?? Boolean(card.in_library ?? card.favourite));
  let title = $derived(displayTitle(card.title));

  let summary = $derived<String>(String((card as any)?.summary ?? '').trim());
  let friends = $derived.by<Friend[]>(() => {
    const raw: any = card as any;
    const list = raw?.friends_who_have ?? raw?.friends_own ?? raw?.friends ?? raw?.owners ?? [];
    return Array.isArray(list) ? (list as Friend[]).slice(0, 8) : [];
  });
  let friendName = (f: Friend) => String(f?.display_name ?? f?.name ?? f?.username ?? '').trim();
  let friendAvatar = (f: Friend) => String(f?.avatar ?? '').trim();
  let showInfo = $derived(hovered && (Boolean(summary) || friends.length > 0));

  // Hover trailer: 5 seconds of rest before anything is fetched or played.
  let trailer = $state('');
  let trailerTried = $state(false);
  let hoverTimer: ReturnType<typeof setTimeout> | undefined;

  function canHover(): boolean {
    return typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia('(hover: hover)').matches;
  }
  function trailerSource(): string {
    const raw: any = card as any;
    return String(raw?.trailer_url ?? raw?.movie_url ?? raw?.steam_trailer ?? '');
  }
  async function loadTrailer() {
    if (trailer || trailerTried || adultHidden) return;
    trailerTried = true;
    const direct = trailerSource();
    if (direct && /^https:\/\//i.test(direct)) {
      trailer = direct;
      return;
    }
    const appid = String((card as any)?.steam_appid ?? '').replace(/\D/g, '');
    if (!appid) return;
    try {
      const res = await fetch(`/api/steam-movie/${appid}`);
      if (!res.ok) return;
      const data = await res.json();
      if (data?.url && /^https:\/\//i.test(String(data.url))) trailer = String(data.url);
    } catch { /* no trailer: the card keeps its cover */ }
  }
  function startHover() {
    if (!canHover()) return;
    hovered = true;
    if (adultHidden || trailer) return;
    if (hoverTimer) clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => { loadTrailer(); }, 5000);
  }
  function endHover() {
    hovered = false;
    if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = undefined; }
    trailer = '';
    trailerTried = false;
  }

  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };
  function kindOf(): string {
    if (locale === 'en') return KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '';
    return (card.kind_label ?? '').trim() || card.kind || '';
  }
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  let sizeLabel = $derived.by(() => {
    if (card.file_size_label) return normalizeSize(card.file_size_label);
    if (card.version) return `${locale === 'en' ? 'v' : 'نسخه'} ${card.version}`;
    return '';
  });
  let downloadsLabel = $derived(
    locale === 'en'
      ? `${fa(Number(card.download_count ?? 0))} downloads`
      : `${fa(Number(card.download_count ?? 0))} دانلود`
  );
  let hasRating = $derived(Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0);
</script>

<article class="scard" onmouseenter={startHover} onmouseleave={endHover}>
  <a class="scard-capsule" class:adult-host={adultHidden} href={href} tabindex="-1" aria-hidden="true" title={title}
     onclick={(event) => adultClickReveal(card.is_adult, art.image || card.cover, event)}>
    {#if trailer}
      <!-- svelte-ignore a11y_media_has_caption -->
      <video class="scard-trailer" src={trailer} autoplay muted loop playsinline preload="auto"
             onerror={() => { trailer = ''; }}></video>
    {:else if coverOk}
      <img class:adult-blur={adultHidden} class:darkened={Boolean(overlayLabel)} src={art.image} alt="" loading={index < 3 ? 'eager' : 'lazy'} decoding="async"
           fetchpriority={index < 2 ? 'high' : 'low'} onerror={() => (broken = true)} />
      {#if overlayLabel}<span class="cc-overlay" dir="auto">{overlayLabel}</span>{/if}
      {#if adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
      {#if card.ai_made}<span class="ai-corner">ساخته شده با هوش مصنوعی</span>{/if}
      {#if card.is_paid && card.price_toman}<span class="paid-corner">پولی — {Number(card.price_toman).toLocaleString('en-US')} تومان</span>{/if}
    {:else}
      <span class="scard-letter">{initialFor(card.title)}</span>
    {/if}
    {#if kindOf() && !overlayLabel}<span class="scard-badge"><KindWord kind={card.kind} label={kindOf()} {locale} height={14} /></span>{/if}
    {#if hasRating}
      <span class="scard-starplate" title={locale === 'en' ? `Rated ${Number(card.rating_avg ?? 0).toFixed(1)} of 5` : `امتیاز ${Number(card.rating_avg ?? 0).toFixed(1)} از ۵`}>
        <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                    size={18} variant="number" />
      </span>
    {/if}
    {#if showInfo}
      <span class="scard-info" aria-hidden="true">
        {#if summary}<span class="scard-info-sum" dir="auto">{summary}</span>{/if}
        {#if friends.length}
          <span class="scard-friends">
            <span class="scard-friends-label">{locale === 'en' ? 'Friends who have it' : 'دوستانی که دارنش'}</span>
            <span class="scard-friends-row">
              {#each friends as f, i (f?.public_id ?? f?.username ?? i)}
                <span class="scard-friend" title={friendName(f)}>
                  {#if friendAvatar(f)}
                    <img src={friendAvatar(f)} alt="" loading="lazy" decoding="async" />
                  {:else}
                    <span>{(friendName(f) || '?').charAt(0)}</span>
                  {/if}
                </span>
              {/each}
            </span>
          </span>
        {/if}
      </span>
    {/if}
  </a>

  <div class="scard-body">
    <a class="scard-title" href={href}>{title}</a>
    <div class="scard-meta">
      <div class="scard-meta-lines">
        {#if sizeLabel}
          <span class="scard-size"><bdi dir="auto">{sizeLabel}</bdi></span>
        {/if}
        <span class="scard-dl"><bdi dir="auto">{downloadsLabel}</bdi></span>
      </div>
      <span class="scard-save">
        {#if signedIn}
          <SaveButton active={isSaved} size={14}
                      label={isSaved
                        ? (locale === 'en' ? `Remove ${title} from library` : `«${title}» رو از کتابخانه بردار`)
                        : (locale === 'en' ? `Save ${title} to library` : `«${title}» رو ذخیره کن`)}
                      onToggle={() => onToggle?.(card.slug ?? '')} />
        {:else}
          <SaveButton active={false} size={14} href="/auth"
                      label={locale === 'en' ? 'Sign in to save' : 'برای ذخیره کردن وارد شو'} />
        {/if}
      </span>
    </div>
  </div>
</article>

<style>
  .scard{min-width:0;display:flex;flex-direction:column;gap:6px;background:var(--surface-2);transform-origin:center;transition:transform 200ms ease-out}
  .scard-capsule{position:relative;display:block;width:100%;aspect-ratio:2/3;overflow:hidden;background:var(--paper);transition:transform .18s var(--ease-out)}
  .scard:active .scard-capsule{transform:scale(.985)}
  .scard-capsule img{position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;object-position:center top;display:block}
  .scard-trailer{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;background:#000;pointer-events:none}
  .scard-letter{position:absolute;inset:0;display:grid;place-items:center;width:100%;height:100%;background:var(--paper);font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);color:var(--accent)}
  .scard-capsule img.darkened{filter:brightness(.5)}
  .cc-overlay{position:absolute;inset:0;z-index:1;display:grid;place-items:center;padding:10%;pointer-events:none;background:linear-gradient(180deg,rgba(0,0,0,.25),rgba(0,0,0,.45));color:#fff;font-family:'Ritro Sorena',var(--face-display);font-weight:800;font-size:clamp(17px,1.5vw,26px);line-height:1.2;letter-spacing:0;text-align:center;text-shadow:0 1px 2px rgba(0,0,0,.6)}
  .scard-badge{position:absolute;z-index:2;inset-block-start:0;inset-inline-start:0;padding:3px 7px;background:var(--paper);color:var(--ink);font-size:var(--fs-cap);line-height:1.5}
  .scard-info{position:absolute;inset-inline:0;bottom:0;z-index:3;display:grid;gap:6px;padding:8px;background:rgba(0,0,0,.86);border-top:1px solid var(--gd-line-2,#2c2c2c);pointer-events:none;text-align:start}
  .scard-info-sum{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;font-size:11.5px;line-height:1.7;color:#dcdcdc}
  .scard-friends{display:grid;gap:4px}
  .scard-friends-label{font-size:10.5px;line-height:1.4;color:#a8a8a8}
  .scard-friends-row{display:flex;flex-wrap:wrap;gap:4px}
  .scard-friend{width:22px;height:22px;display:grid;place-items:center;background:#121212;border:1px solid #2c2c2c;overflow:hidden;font-size:10px;font-weight:700;color:#fff;line-height:1}
  .scard-friend img{width:100%;height:100%;object-fit:cover;display:block}
  .scard-body{display:grid;gap:4px;padding:0 8px 8px;min-width:0}
  .scard-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);line-height:1.45;color:var(--ink);display:block;max-height:2.9em;overflow:hidden;overflow-wrap:anywhere}
  .scard-meta{display:flex;align-items:flex-start;gap:5px;min-width:0;font-size:var(--fs-cap);line-height:1.5;color:var(--w-56)}
  .scard-meta-lines{display:grid;gap:1px;min-width:0;flex:1 1 auto}
  .scard-size,.scard-dl{display:block;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .scard-size{color:var(--accent);font-weight:700}
  .scard-save{margin-inline-start:auto;flex:none;display:inline-flex;align-items:center}
  @media (hover:hover){
    .scard:hover{transform:scale(1.05) rotate(1.5deg)}
  }
  @media (prefers-reduced-motion:reduce){
    .scard,.scard-capsule{transition:none}
    .scard:hover{transform:none}
    .scard:active .scard-capsule{transform:none}
  }
</style>
