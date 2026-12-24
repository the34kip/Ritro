<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import RoleStar from '$lib/components/RoleStar.svelte';
  import ProBadge from '$lib/components/ProBadge.svelte';
  import { safeMediaUrl } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';
  import { achIcon, achLabel, achDate, type AchItem } from '$lib/ach';
  let { data } = $props();
  let member = $derived(data.member ?? {});
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  let joined = $derived(
    member.joined_at ? new Date(member.joined_at).toLocaleDateString('fa-IR', { year: 'numeric', month: 'long', timeZone: 'Asia/Tehran' }) : ''
  );
  let banner = $derived(safeMediaUrl(member.banner));
  let avatar = $derived(safeMediaUrl(member.avatar_url));
  let background = $derived(/^#[0-9a-fA-F]{6}$/.test(String(member.background ?? '')) ? String(member.background) : '');
  let accent = $derived(/^#[0-9a-fA-F]{6}$/.test(String(member.accent ?? '')) ? String(member.accent) : '');
  let pinned = $derived<any[]>(Array.isArray(member.pinned_games) ? member.pinned_games : []);
  let favourites = $derived<any[]>(Array.isArray(member.favourites) ? member.favourites : []);
  let favouritesTotal = $derived(Number(member.favourites_total || favourites.length) || 0);
  let friends = $derived<any[]>(Array.isArray(member.friends) ? member.friends : []);
  let friendsTotal = $derived(Number(member.friends_total || friends.length) || 0);
  let steam = $derived<any>(member.steam && member.steam.linked ? member.steam : null);
  let steamStats = $derived<any>(steam && steam.stats ? steam.stats : null);
  let steamProfileUrl = $derived(/^https:\/\/steamcommunity\.com\//i.test(String(steam?.profile_url ?? '')) ? String(steam.profile_url) : '');
  let ach = $derived(member.achievements && Array.isArray(member.achievements.games) ? member.achievements : null);
  let level = $derived(Number(member.level || 0));
  const faHours = (value: number) => Number(value || 0).toLocaleString('fa-IR', { maximumFractionDigits: 1 });
  // Release 104: the member's colours stay a small accent only; the page stays black.
  let lookStyle = $derived(
    `${accent ? `--profile-accent:${accent};` : ''}${background ? `--profile-bg:${background};` : ''}`
  );
  let showcaseGames = $derived(pinned.length ? pinned : favourites.slice(0, 6));
  let showcaseTitle = $derived(pinned.length ? 'ویترین بازی‌های محبوب' : 'بازی‌های محبوب');
</script>

<Seo
  title={`${member.display_name || member.username || 'کاربر'} | ریتروهاب`}
  description={`پروفایل ${member.display_name || member.username || 'کاربر'} در ریترو؛ بازی‌ها، اچیومنت‌ها، دوستان و فعالیت.`}
  path={`/member/${member.public_id ?? ''}`}
/>

<section class="page-wrap member" style={lookStyle}>
  <div class="pf-hero">
    {#if banner}
      <div class="pf-hero-art"><img decoding="async" src={banner} alt="" loading="lazy" /></div>
    {:else}
      <div class="pf-hero-art pf-hero-art--preset" aria-hidden="true"></div>
    {/if}
    <div class="pf-hero-bar">
      <span class="pf-hero-name" dir="auto">{member.display_name || member.username}</span>
      {#if member.is_pro}<ProBadge size="sm" />{/if}
      <a class="pf-hero-public" href={`/member/${member.public_id ?? ''}`}>پروفایل عمومی</a>
    </div>
  </div>

  <div class="pf-layout">
    <aside class="pf-rail">
      <div class="pf-idcard">
        <div class="pf-avatar-wrap">
          <span class="pf-avatar" class:is-pro={member.is_pro}>
            {#if avatar}<img decoding="async" src={avatar} alt="" loading="lazy" width="120" height="120" />{:else}{(member.display_name || member.username || 'R').slice(0, 1)}{/if}
          </span>
          {#if level > 1}<span class="pf-level-badge" title={`لول ${fa(level)}`}><b>{fa(level)}</b></span>{/if}
        </div>
        <div class="pf-idtext">
          <h1><bdi dir="auto">{member.display_name || member.username}</bdi><RoleStar role={member.role ?? ''} pro={Boolean(member.is_pro)} size={18} /></h1>
          {#if joined}<p class="pf-joined">عضو از {joined}</p>{/if}
          {#if member.bio}<p class="pf-bio" dir="auto">{member.bio}</p>{/if}
        </div>
      </div>

      <div class="pf-block">
        <h2 class="pf-block-title">نشان‌ها</h2>
        <ul class="pf-badges">
          <li><span class="pf-badge-ico">★</span><span>لول {fa(Math.max(1, level))}</span></li>
          {#if member.is_pro}<li><span class="pf-badge-ico">◈</span><span>حساب پرو</span></li>{/if}
          {#if member.role}<li><span class="pf-badge-ico">✦</span><span>عضو تیم ریترو</span></li>{/if}
          {#if ach && ach.total > 0}<li><span class="pf-badge-ico">✓</span><span>{fa(ach.unlocked)} اچیومنت</span></li>{/if}
        </ul>
      </div>

      <div class="pf-block">
        <h2 class="pf-block-title">دوستان <span class="pf-count">{fa(friendsTotal)}</span></h2>
        {#if friends.length}
          <ul class="pf-friends">
            {#each friends as friend (friend.public_id)}
              <li>
                <a class="pf-friend" href={friend.url || `/member/${friend.public_id}`} title={friend.display_name}>
                  <span class="pf-friend-ava">
                    {#if safeMediaUrl(friend.avatar_url)}<img src={safeMediaUrl(friend.avatar_url)} alt="" loading="lazy" decoding="async" />{:else}{String(friend.display_name || 'R').slice(0, 1)}{/if}
                  </span>
                  <span class="pf-friend-name">{friend.display_name}</span>
                </a>
              </li>
            {/each}
          </ul>
          {#if friendsTotal > friends.length}<p class="pf-more">{fa(friendsTotal - friends.length)} دوست دیگه</p>{/if}
        {:else}
          <p class="pf-empty">هنوز دوستی اضافه نشده</p>
        {/if}
      </div>

      <div class="pf-block">
        <h2 class="pf-block-title">فعالیت</h2>
        <dl class="pf-stats">
          <div><dt>نظر</dt><dd>{fa(member.comments)}</dd></div>
          <div><dt>ستارهٔ گرفته</dt><dd>{fa(member.stars_received)}</dd></div>
          {#if member.listings_published}<div><dt>مطلب منتشرشده</dt><dd>{fa(member.listings_published)}</dd></div>{/if}
          {#if pinned.length}<div><dt>پین‌شده</dt><dd>{fa(pinned.length)}</dd></div>{/if}
          <div><dt>کتابخانه</dt><dd>{fa(favouritesTotal)}</dd></div>
        </dl>
      </div>
    </aside>

    <main class="pf-main">
      {#if showcaseGames.length}
        <section class="pf-block pf-showcase">
          <header class="pf-block-head">
            <h2 class="pf-block-title">{showcaseTitle}</h2>
            {#if !pinned.length && favouritesTotal > favourites.length}<span class="pf-count">{fa(favouritesTotal)}</span>{/if}
          </header>
          <div class="pf-showcase-grid">
            {#each showcaseGames as game (game.id)}
              {@const gameHidden = adultBlurred(game.is_adult, game.cover)}
              <a class="pf-game" href={game.url || `/downloads/${game.slug}`}
                 onclick={(event) => adultClickReveal(game.is_adult, game.cover, event)}>
                <span class="pf-game-cover" class:adult-host={gameHidden}>
                  {#if safeMediaUrl(game.cover)}<img class:adult-blur={gameHidden} decoding="async" src={safeMediaUrl(game.cover)} alt="" loading="lazy" />{/if}
                  {#if gameHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
                </span>
                <span class="pf-game-name">{game.title}</span>
              </a>
            {/each}
          </div>
        </section>
      {/if}

      {#if ach && ach.games.length}
        <section class="pf-block pf-ach">
          <header class="pf-block-head">
            <h2 class="pf-block-title">اچیومنت‌ها</h2>
            <span class="pf-ach-total">{fa(ach.unlocked)} از {fa(ach.total)} · {fa(ach.percent)}٪</span>
          </header>
          <div class="pf-ach-bar pf-ach-bar--all" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={ach.percent}>
            <span style={`width:${ach.percent}%`}></span>
          </div>
          <div class="pf-ach-games">
            {#each ach.games as game (game.appid)}
              <article class="pf-ach-game">
                <header class="pf-ach-game-head">
                  <h3><bdi dir="auto">{game.game_title}</bdi></h3>
                  <span class="pf-ach-count">{fa(game.unlocked)} / {fa(game.total)} · {fa(game.percent)}٪</span>
                </header>
                <div class="pf-ach-bar" role="progressbar" aria-label={`پیشرفت اچیومنت‌های ${game.game_title}`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={game.percent}>
                  <span style={`width:${game.percent}%`}></span>
                </div>
                <ul class="pf-ach-list">
                  {#each game.achievements as item (item.api_name)}
                    {@const icon = achIcon(game.appid, item as AchItem)}
                    <li class="pf-ach-item" class:is-locked={!item.unlocked} title={achLabel(item as AchItem)}>
                      <span class="pf-ach-ico">
                        {#if icon}<img src={icon} alt="" width="48" height="48" loading="lazy" decoding="async" />{:else}<span class="pf-ach-blank" aria-hidden="true">{achLabel(item as AchItem).slice(0, 1)}</span>{/if}
                      </span>
                      <span class="pf-ach-text">
                        <b dir="auto">{achLabel(item as AchItem)}</b>
                        {#if item.unlocked && item.unlocked_at}<time datetime={item.unlocked_at ?? undefined}>{achDate(item.unlocked_at)}</time>{/if}
                      </span>
                    </li>
                  {/each}
                </ul>
              </article>
            {/each}
          </div>
        </section>
      {/if}

      {#if steam}
        <section class="pf-block pf-steam">
          <header class="pf-block-head">
            <h2 class="pf-block-title">استیم{#if steam.persona} <span class="pf-steam-persona">{steam.persona}</span>{/if}</h2>
            {#if steamProfileUrl}<a class="pf-steam-link" href={steamProfileUrl} target="_blank" rel="noopener nofollow">پروفایل استیم</a>{/if}
          </header>
          {#if steamStats && steamStats.status === 'ok'}
            <dl class="pf-stats pf-stats--wide">
              <div><dt>بازی‌ها</dt><dd>{fa(steamStats.games_count)}</dd></div>
              <div><dt>اچیومنت‌ها</dt><dd>{fa(steamStats.achievements ?? 0)}</dd></div>
              <div><dt>پلی‌تایم</dt><dd>{faHours(steamStats.playtime_hours)} ساعت</dd></div>
            </dl>
          {:else if steamStats && steamStats.status === 'private'}
            <p class="pf-empty">پروفایل استیم این حساب خصوصیه؛ آمار بازی‌ها و اچیومنت‌ها در دسترس نیست</p>
          {:else}
            <p class="pf-empty">آمار استیم الان در دسترس نیست</p>
          {/if}
        </section>
      {/if}

      {#if !showcaseGames.length && !(ach && ach.games.length) && !steam}
        <div class="pf-block pf-empty-box">هنوز چیزی روی این پروفایل نمایش داده نشده</div>
      {/if}
    </main>
  </div>
</section>

<style>
  .member{display:grid;gap:var(--s4)}
  .pf-hero{position:relative;overflow:hidden;background:var(--profile-bg,#0e0e0e);min-height:180px;display:flex;align-items:flex-end}
  .pf-hero-art{position:absolute;inset:0}
  .pf-hero-art img{width:100%;height:100%;object-fit:cover;display:block;filter:brightness(.72)}
  .pf-hero-art--preset{background:linear-gradient(180deg,#161616 0%,#0a0a0a 70%,#050505 100%)}
  .pf-hero-art--preset:after{content:"";position:absolute;inset:0;background:radial-gradient(120% 90% at 15% 0%,rgba(255,255,255,.10),transparent 60%)}
  .pf-hero-bar{position:relative;z-index:1;width:100%;display:flex;align-items:center;gap:var(--s2);padding:10px var(--s4);background:linear-gradient(180deg,transparent,rgba(0,0,0,.82))}
  .pf-hero-name{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);color:#fff}
  .pf-hero-public{margin-inline-start:auto;font-size:var(--fs-cap);color:#cfcfcf}
  .pf-hero-public:hover{color:#fff}
  .pf-layout{display:grid;grid-template-columns:minmax(0,300px) minmax(0,1fr);gap:var(--s4);align-items:start}
  .pf-rail,.pf-main{display:grid;gap:var(--s4);min-width:0}
  .pf-idcard{display:grid;gap:var(--s3);background:var(--surface-2);padding:var(--s3)}
  .pf-avatar-wrap{position:relative;width:120px;height:120px}
  .pf-avatar{display:grid;place-items:center;width:120px;height:120px;overflow:hidden;background:#141414;border:3px solid var(--accent);font-family:var(--face-display);font-weight:800;font-size:48px;color:var(--ink)}
  .pf-avatar.is-pro{border-color:var(--profile-accent,var(--accent))}
  .pf-avatar img{width:100%;height:100%;object-fit:cover}
  .pf-level-badge{position:absolute;inset-inline-end:-8px;inset-block-end:-8px;min-width:36px;height:36px;display:grid;place-items:center;padding:0 6px;background:var(--accent);color:var(--accent-ink);font-family:var(--face-display);font-weight:800;font-size:16px;border:3px solid var(--surface-2)}
  .pf-idtext{display:grid;gap:4px}
  .pf-idtext h1{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin:0;font-size:var(--fs-h3);line-height:1.3}
  .pf-joined{margin:0;font-size:var(--fs-cap);color:var(--w-56)}
  .pf-bio{margin:var(--s2) 0 0;font-size:var(--fs-meta);line-height:1.8;color:var(--text)}
  .pf-block{background:var(--surface-2);padding:var(--s3);display:grid;gap:var(--s2);min-width:0}
  .pf-block-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s2);flex-wrap:wrap}
  .pf-block-title{margin:0;font-family:var(--face-display);font-size:var(--fs-meta);font-weight:800;color:var(--ink);display:flex;align-items:center;gap:8px}
  .pf-count,.pf-more{font-size:var(--fs-cap);color:var(--w-56)}
  .pf-empty{margin:0;font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
  .pf-empty-box{text-align:center;padding:var(--s5);color:var(--w-56)}
  .pf-badges{list-style:none;margin:0;padding:0;display:grid;gap:6px}
  .pf-badges li{display:flex;align-items:center;gap:8px;font-size:var(--fs-cap);color:var(--text)}
  .pf-badge-ico{width:24px;height:24px;display:grid;place-items:center;background:var(--surface-3);color:var(--accent);font-size:12px}
  .pf-friends{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
  .pf-friend{display:grid;gap:4px;min-width:0}
  .pf-friend-ava{display:grid;place-items:center;aspect-ratio:1;overflow:hidden;background:var(--surface-3);font-family:var(--face-display);font-weight:800;color:var(--w-56)}
  .pf-friend-ava img{width:100%;height:100%;object-fit:cover}
  .pf-friend-name{font-size:11px;color:var(--w-72);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .pf-friend:hover .pf-friend-name{color:var(--ink)}
  .pf-stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin:0}
  .pf-stats--wide{grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:var(--s2)}
  .pf-stats div{padding:var(--s2);background:var(--surface-3);min-width:0}
  .pf-stats dt{font-size:11px;color:var(--w-56);line-height:1.6}
  .pf-stats dd{margin:0;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h3);color:var(--ink)}
  .pf-showcase-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:var(--s3)}
  .pf-game{display:grid;gap:5px;min-width:0}
  .pf-game-cover{display:block;aspect-ratio:2/3;overflow:hidden;background:var(--surface-3)}
  .pf-game-cover img{width:100%;height:100%;object-fit:cover}
  .pf-game-name{font-size:var(--fs-cap);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .pf-game:hover .pf-game-name{color:var(--profile-accent,var(--accent))}
  .pf-ach-total{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .pf-ach-bar{height:6px;background:var(--surface-3);overflow:hidden}
  .pf-ach-bar--all{height:8px}
  .pf-ach-bar span{display:block;height:100%;background:var(--accent)}
  .pf-ach-games{display:grid;gap:var(--s3)}
  .pf-ach-game{display:grid;gap:var(--s2);padding:var(--s3);background:var(--surface-3)}
  .pf-ach-game-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s2);flex-wrap:wrap}
  .pf-ach-game-head h3{margin:0;font-size:var(--fs-meta);color:var(--ink)}
  .pf-ach-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .pf-ach-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
  .pf-ach-item{display:flex;align-items:center;gap:8px;min-width:0;padding:6px;background:var(--surface-2)}
  .pf-ach-ico{width:48px;height:48px;flex:none;display:grid;place-items:center;overflow:hidden;background:#0a0a0a}
  .pf-ach-ico img{width:100%;height:100%;object-fit:contain}
  .pf-ach-blank{width:100%;height:100%;display:grid;place-items:center;font-family:var(--face-display);font-weight:800;color:var(--w-56)}
  .pf-ach-item.is-locked .pf-ach-ico img{filter:grayscale(1) brightness(.55)}
  .pf-ach-item.is-locked .pf-ach-text b{color:var(--w-56)}
  .pf-ach-text{display:grid;gap:2px;min-width:0}
  .pf-ach-text b{font-size:var(--fs-cap);font-weight:700;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .pf-ach-text time{font-size:11px;color:var(--w-56)}
  .pf-steam-persona{color:var(--w-56);font-size:var(--fs-cap);font-weight:400}
  .pf-steam-link{font-size:var(--fs-cap);color:var(--profile-accent,var(--text))}
  @media (max-width:860px){
    .pf-layout{grid-template-columns:1fr}
    .pf-showcase-grid{grid-template-columns:repeat(auto-fill,minmax(96px,1fr))}
  }
</style>
