<script lang="ts">
  /**
   * /m — Ritro Mobile home, laid out after the Steam mobile store home:
   * a featured hero card, horizontal 2:3 cover shelves, friends strip and quick rows.
   * Only account-side data (shop, launcher library, social state, Minecraft, wallet);
   * no download listings or feed routes are called (owner rule 2026-12-24).
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type ShopItem = { id: number; key: string; name: string; description: string; kind: string; rarity: string; price_rp: number; owned?: boolean };
  type Game = { id: number; title: string; slug?: string; steam_appid?: number; version?: string; kind?: string; source?: string; cover?: string };
  type Person = { user_id: number; username?: string; display_name?: string; avatar?: string; status?: string; game_title?: string };
  type Social = { friends?: Person[]; playing?: Person[]; incoming?: Person[]; invites?: unknown[]; unread?: Record<string, number>; friend_code?: string };

  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || '') : '');
  let items = $state<ShopItem[]>([]);
  let games = $state<Game[]>([]);
  let social = $state<Social | null>(null);
  let minecraft = $state<any>(null);
  let loading = $state(true);
  let copying = $state(false);

  const KIND_FA: Record<string, string> = {
    profile_background: 'پس‌زمینه پروفایل', profile_background_animated: 'پس‌زمینه متحرک',
    avatar_frame: 'قاب آواتار', badge: 'نشان', showcase: 'ویترین پروفایل', avatar_animated: 'آواتار متحرک'
  };
  const RARITY_FA: Record<string, string> = { common: 'معمولی', rare: 'کمیاب', epic: 'حماسی', legendary: 'افسانه‌ای' };
  const ICON_BY_KIND: Record<string, string> = {
    profile_background: 'image', profile_background_animated: 'image', avatar_frame: 'user',
    badge: 'star', showcase: 'library', avatar_animated: 'user'
  };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');
  const kindLabel = (k: string) => KIND_FA[k] || k || 'کالا';
  const rarityLabel = (r: string) => RARITY_FA[r] || r || 'معمولی';
  const iconOf = (k: string) => ICON_BY_KIND[k] || 'star';

  function gameKey(g: Game): string {
    if (g.id && g.id > 0) return String(g.id);
    return String(g.slug || g.title || '');
  }
  function initialOf(p: Person): string {
    return String(p?.display_name || p?.username || 'R').trim().slice(0, 1).toUpperCase() || 'R';
  }
  const statusFa = (s?: string) => ({ online: 'آنلاین', playing: 'در حال بازی', away: 'غایب', offline: 'آفلاین' } as Record<string, string>)[String(s || 'offline')] || 'آفلاین';

  let heroItem = $derived(items[0] || null);
  let onlineFriends: Person[] = $derived.by(() => {
    const seen = new Set<number>();
    const out: Person[] = [];
    const all = [...(social?.playing || []), ...(social?.friends || [])];
    for (const p of all) {
      if (!p || seen.has(p.user_id)) continue;
      if (!(p.status && p.status !== 'offline') && !(social?.playing || []).some((x) => x.user_id === p.user_id)) continue;
      seen.add(p.user_id);
      out.push(p);
      if (out.length >= 4) break;
    }
    return out;
  });
  let friendsCount = $derived((social?.friends || []).length);

  onMount(async () => {
    const jobs: Promise<unknown>[] = [
      api<{ items: ShopItem[] }>('/api/shop/items').then((r) => { items = r.items ?? []; }).catch(() => {}),
      api<any>('/api/mobile/minecraft').then((r) => { minecraft = r; }).catch(() => {})
    ];
    if (currentUser) {
      jobs.push(api<{ items: Game[] }>('/api/launcher/library').then((r) => { games = r.items ?? []; }).catch(() => {}));
      jobs.push(api<Social>('/api/launcher/social/state').then((r) => { social = r; }).catch(() => {}));
    }
    await Promise.all(jobs);
    loading = false;
  });

  async function copyServer() {
    if (!minecraft) return;
    const addr = `${minecraft.server_host || ''}${minecraft.server_port ? ':' + minecraft.server_port : ''}`;
    try { await navigator.clipboard?.writeText(addr); copying = true; setTimeout(() => (copying = false), 1600); } catch {}
  }
</script>

<section class="m-header">
  <span class="m-eyebrow">RITRO MOBILE</span>
  {#if currentUser}
    <h1 class="m-h1">سلام {displayName || 'رفیق'}</h1>
    <p class="m-sub">کتابخانه‌ات، دوستان و فروشگاه RP اینجاست. بازی‌ها روی گوشی خودت نصب می‌شوند؛ اینجا فایل بازی دانلود نمی‌شود.</p>
  {:else}
    <h1 class="m-h1">ریترو موبایل</h1>
    <p class="m-sub">دوست‌ها، چت، LAN مجازی، فروشگاه RP و کتابخانه حسابت در یک اپ.</p>
    <div class="m-actions" style="margin-top:8px">
      <a class="m-btn" style="width:auto" href="/auth">ورود به حساب</a>
      <a class="m-btn ghost" style="width:auto" href="/m/shop">فروشگاه RP</a>
    </div>
  {/if}
</section>

{#if heroItem}
  <section class="m-sec">
    <div class="m-hero">
      <div>
        <span class="m-eyebrow">فروشگاه RP</span>
        <h2 class="m-hero-title">{heroItem.name}</h2>
        <p class="m-hero-desc">{heroItem.description || kindLabel(heroItem.kind)}</p>
      </div>
      <div class="m-hero-foot">
        <span class="m-price">{fa(heroItem.price_rp)} RP</span>
        <div class="m-hero-actions">
          <a class="m-btn small" href="/m/shop">دیدن در فروشگاه</a>
        </div>
      </div>
    </div>
  </section>
{/if}

{#if currentUser}
  <section class="m-sec flush">
    <div class="m-sec-head" style="padding:0 14px">
      <h2 class="m-sec-title">کتابخانهٔ من</h2>
      <a class="m-sec-more" href="/m/games">همه</a>
    </div>
    {#if loading}
      <p class="m-muted" style="padding:0 14px">در حال خواندن کتابخانه...</p>
    {:else if games.length}
      <div class="m-scroller">
        {#each games.slice(0, 12) as game, gi (gameKey(game) + ':' + gi)}
          <a class="m-cover-card" href={`/m/game/${encodeURIComponent(gameKey(game))}`}>
            <div class="m-cover">
              {#if game.cover}
                <img src={game.cover} alt={game.title} loading="lazy" decoding="async" />
              {:else}
                <img class="px" src="/assets/icons/pixel/gamepad.png" width="34" height="34" alt="" />
              {/if}
            </div>
            <span class="m-cover-title">{game.title || 'بازی نصب‌شده'}</span>
            <span class="m-cover-sub">{game.version ? `نسخه ${game.version}` : (game.source === 'steam' ? 'استیم' : 'لانچر')}</span>
          </a>
        {/each}
      </div>
    {:else}
      <div class="m-card">
        <p class="m-sub">هنوز بازی‌ای روی حسابت ثبت نشده. لانچر را روی کامپیوتر باز کن تا بازی‌هایت اینجا ظاهر شوند.</p>
      </div>
    {/if}
  </section>

  <section class="m-sec flush">
    <div class="m-sec-head" style="padding:0 14px">
      <h2 class="m-sec-title">دوستان آنلاین <span class="m-muted">({fa(onlineFriends.length)} از {fa(friendsCount)})</span></h2>
      <a class="m-sec-more" href="/m/friends">دوستان</a>
    </div>
    {#if onlineFriends.length}
      <div class="m-list">
        {#each onlineFriends as p (p.user_id)}
          <a class="m-person" href={`/m/chat/${p.user_id}?name=${encodeURIComponent(String(p.display_name || p.username || 'دوست'))}`}>
            <span class="m-person-info">
              <span class="m-avatar sm">{#if p.avatar}<img src={p.avatar} alt="" />{:else}{initialOf(p)}{/if}</span>
              <span class="m-row-info">
                <span class="m-name">{p.display_name || p.username || 'کاربر'}</span>
                <span class="m-meta">{p.status === 'playing' && p.game_title ? `در حال بازی: ${p.game_title}` : statusFa(p.status)}</span>
              </span>
            </span>
            <span class={`m-dot ${p.status === 'playing' ? 'play' : 'on'}`}></span>
          </a>
        {/each}
      </div>
    {:else}
      <p class="m-muted" style="padding:0 14px">{loading ? 'در حال خواندن دوستان...' : 'الان کسی از دوستانت آنلاین نیست.'}</p>
    {/if}
  </section>
{/if}

<section class="m-sec flush">
  <div class="m-sec-head" style="padding:0 14px">
    <h2 class="m-sec-title">فروشگاه RP</h2>
    <a class="m-sec-more" href="/m/shop">همه کالاها</a>
  </div>
  {#if loading}
    <p class="m-muted" style="padding:0 14px">در حال خواندن فروشگاه...</p>
  {:else if items.length}
    <div class="m-scroller">
      {#each items.slice(0, 8) as item, ii (item.key + ':' + ii)}
        <a class="m-cover-card" href="/m/shop">
          <div class="m-item-art">
            <img src={`/assets/icons/pixel/${iconOf(item.kind)}.png`} width="36" height="36" alt="" />
          </div>
          <span class="m-cover-title">{item.name}</span>
          <span class="m-cover-sub">{fa(item.price_rp)} RP {item.owned ? '· داری' : ''}</span>
        </a>
      {/each}
    </div>
  {:else}
    <p class="m-muted" style="padding:0 14px">الان کالایی در فروشگاه نیست.</p>
  {/if}
</section>

{#if minecraft?.enabled}
  <section class="m-sec">
    <div class="m-card">
      <div class="m-row">
        <div>
          <div class="m-meta">سرور ماینکرفت</div>
          <bdi dir="ltr" class="m-name">{minecraft.server_host}{minecraft.server_port ? ':' + minecraft.server_port : ''}</bdi>
        </div>
        <button class="m-btn small ghost" type="button" onclick={copyServer}>{copying ? 'کپی شد' : 'کپی'}</button>
      </div>
      <a class="m-sub" style="color:var(--m-accent)" href="/m/minecraft">جزئیات سرور</a>
    </div>
  </section>
{/if}

<section class="m-sec">
  <h2 class="m-sec-title">دسترسی سریع</h2>
  <nav class="m-menu-list">
    <a class="m-menu-row" href="/m/lan">
      <img src="/assets/icons/pixel/puzzle.png" width="20" height="20" alt="" />
      <span class="m-menu-label">بازی با دوستان روی LAN مجازی</span>
      <span class="m-menu-arrow">&#8249;</span>
    </a>
    <a class="m-menu-row" href="/m/friends">
      <img src="/assets/icons/pixel/comment.png" width="20" height="20" alt="" />
      <span class="m-menu-label">دوستان و چت</span>
      <span class="m-menu-arrow">&#8249;</span>
    </a>
    <a class="m-menu-row" href="/download">
      <img src="/assets/icons/pixel/download.png" width="20" height="20" alt="" />
      <span class="m-menu-label">لانچر ویندوز</span>
      <span class="m-menu-arrow">&#8249;</span>
    </a>
    <a class="m-menu-row" href="/m/me">
      <img src="/assets/icons/pixel/user.png" width="20" height="20" alt="" />
      <span class="m-menu-label">پروفایل و نصب اپ</span>
      <span class="m-menu-arrow">&#8249;</span>
    </a>
  </nav>
</section>
