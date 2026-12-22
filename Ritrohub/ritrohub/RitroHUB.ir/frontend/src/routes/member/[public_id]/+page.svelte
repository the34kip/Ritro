<script lang="ts">
  import Seo from '$lib/components/Seo.svelte';
  import RoleStar from '$lib/components/RoleStar.svelte';
  import ProBadge from '$lib/components/ProBadge.svelte';
  import { safeMediaUrl } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';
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
  // Release 101: the account's library (محبوب‌ها) and the linked Steam stats, both public.
  let favourites = $derived<any[]>(Array.isArray(member.favourites) ? member.favourites : []);
  let favouritesTotal = $derived(Number(member.favourites_total || favourites.length) || 0);
  let steam = $derived<any>(member.steam && member.steam.linked ? member.steam : null);
  let steamStats = $derived<any>(steam && steam.stats ? steam.stats : null);
  let steamProfileUrl = $derived(/^https:\/\/steamcommunity\.com\//i.test(String(steam?.profile_url ?? '')) ? String(steam.profile_url) : '');
  // Release 105: the account's own achievements (pushed by the launcher), grouped per game.
  let ach = $derived(member.achievements && Array.isArray(member.achievements.games) ? member.achievements : null);
  const faHours = (value: number) => Number(value || 0).toLocaleString('fa-IR', { maximumFractionDigits: 1 });
  // Release 104: the member's colours stay a small accent only; the page stays black.
  let lookStyle = $derived(accent ? `--profile-accent:${accent}` : '');
</script>

<Seo
  title={`${member.display_name || member.username || 'کاربر'} | ریتروهاب`}
  description={`صفحهٔ ${member.display_name || member.username || 'کاربر'} در ریترو؛ نظرها، ستاره‌ها و مطالب منتشرشده.`}
  path={`/member/${member.public_id ?? ''}`}
/>

<section class="page-wrap member" style={lookStyle}>
  <div class="profile-shell">
    <span class="eyebrow">MEMBER</span>
    {#if banner}
      <div class="banner"><img decoding="async" src={banner} alt="" loading="lazy" /></div>
    {/if}
    <header class="head">
      <span class="avatar">
        {#if avatar}<img decoding="async" src={avatar} alt="" loading="lazy" width="72" height="72" />{:else}{(member.display_name || member.username || 'R').slice(0, 1)}{/if}
      </span>
      <div class="who">
        <h1><bdi dir="auto">{member.display_name || member.username}</bdi><RoleStar role={member.role ?? ''} pro={Boolean(member.is_pro)} size={18} />{#if member.is_pro}<ProBadge size="md" />{/if}</h1>
        {#if Number(member.level) > 1}<p class="level">لول {fa(member.level)}</p>{/if}
        {#if joined}<p class="muted">از {joined}</p>{/if}
      </div>
    </header>

    {#if member.bio}
      <p class="bio" dir="auto">{member.bio}</p>
    {/if}

    <dl class="stats">
      <div><dt>نظر</dt><dd>{fa(member.comments)}</dd></div>
      <div><dt>ستارهٔ گرفته</dt><dd>{fa(member.stars_received)}</dd></div>
      {#if member.listings_published}<div><dt>مطلب منتشرشده</dt><dd>{fa(member.listings_published)}</dd></div>{/if}
    </dl>

    {#if pinned.length}
      <section class="pinned">
        <h2>بازی‌های محبوبِ پین‌شده</h2>
        <div class="pinned-grid">
          {#each pinned as game (game.id)}
            {@const gameHidden = adultBlurred(game.is_adult, game.cover)}
            <a class="pinned-card" href={game.url || `/downloads/${game.slug}`}
               onclick={(event) => adultClickReveal(game.is_adult, game.cover, event)}>
              <span class="pinned-cover" class:adult-host={gameHidden}>
                {#if safeMediaUrl(game.cover)}<img class:adult-blur={gameHidden} decoding="async" src={safeMediaUrl(game.cover)} alt="" loading="lazy" />{/if}
                {#if gameHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
              </span>
              <span class="pinned-name">{game.title}</span>
            </a>
          {/each}
        </div>
      </section>
    {/if}

    {#if favourites.length}
      <section class="pinned favourites">
        <h2>بازی‌های محبوب <span class="count">{fa(favouritesTotal)}</span></h2>
        <div class="pinned-grid">
          {#each favourites as game (game.id)}
            {@const gameHidden = adultBlurred(game.is_adult, game.cover)}
            <a class="pinned-card" href={game.url || `/downloads/${game.slug}`}
               onclick={(event) => adultClickReveal(game.is_adult, game.cover, event)}>
              <span class="pinned-cover" class:adult-host={gameHidden}>
                {#if safeMediaUrl(game.cover)}<img class:adult-blur={gameHidden} decoding="async" src={safeMediaUrl(game.cover)} alt="" loading="lazy" />{/if}
                {#if gameHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
              </span>
              <span class="pinned-name">{game.title}</span>
            </a>
          {/each}
        </div>
      </section>
    {/if}

    {#if ach && ach.games.length}
      <section class="achievements">
        <h2>اچیومنت‌ها <span class="ach-total">{fa(ach.unlocked)} از {fa(ach.total)}</span></h2>
        <div class="ach-games">
          {#each ach.games as game (game.appid)}
            <article class="ach-game">
              <header class="ach-game-head">
                <h3><bdi dir="auto">{game.game_title}</bdi></h3>
                <span class="ach-count">{fa(game.unlocked)} / {fa(game.total)} · {fa(game.percent)}٪</span>
              </header>
              <div class="ach-bar" role="progressbar" aria-label={`پیشرفت اچیومنت‌های ${game.game_title}`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={game.percent}>
                <span style={`width:${game.percent}%`}></span>
              </div>
              <ul class="ach-list">
                {#each game.achievements as item (item.api_name)}
                  <li class="ach-item" class:is-locked={!item.unlocked} title={item.api_name}>
                    {#if safeMediaUrl(item.icon_url)}
                      <img src={safeMediaUrl(item.icon_url)} alt="" width="40" height="40" loading="lazy" decoding="async" referrerpolicy="no-referrer" />
                    {:else}
                      <span class="ach-icon-blank" aria-hidden="true">{item.api_name.slice(0, 1).toUpperCase()}</span>
                    {/if}
                    <span class="ach-name" dir="ltr">{item.api_name}</span>
                  </li>
                {/each}
              </ul>
            </article>
          {/each}
        </div>
      </section>
    {/if}

    {#if steam}
      <section class="steam-stats">
        <h2>استیم{#if steam.persona} <span class="steam-persona">{steam.persona}</span>{/if}</h2>
        {#if steamStats && steamStats.status === 'ok'}
          <p class="steam-line" dir="auto">
            <span>بازی‌ها: {fa(steamStats.games_count)}</span>
            <span aria-hidden="true">·</span>
            <span>اچیومنت‌ها: {fa(steamStats.achievements ?? 0)}</span>
            <span aria-hidden="true">·</span>
            <span>پلی‌تایم: {faHours(steamStats.playtime_hours)} ساعت</span>
          </p>
        {:else if steamStats && steamStats.status === 'private'}
          <p class="muted">پروفایل استیم این حساب خصوصیه؛ آمار بازی‌ها و اچیومنت‌ها در دسترس نیست</p>
        {:else}
          <p class="muted">آمار استیم الان در دسترس نیست</p>
        {/if}
        {#if steamProfileUrl}
          <a class="steam-link" href={steamProfileUrl} target="_blank" rel="noopener nofollow">پروفایل استیم</a>
        {/if}
      </section>
    {/if}
  </div>
</section>

<style>
  .member{display:grid;gap:var(--s4)}
  .profile-shell{display:grid;gap:var(--s4)}
  .banner{width:100%;max-height:180px;overflow:hidden;background:var(--surface-2)}
  .banner img{width:100%;height:180px;object-fit:cover}
  .head{display:flex;align-items:center;gap:var(--s4);flex-wrap:wrap}
  .avatar{width:72px;height:72px;flex:none;overflow:hidden;background:var(--surface-2);display:grid;place-items:center;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h2);color:var(--ink)}
  .avatar img{width:100%;height:100%;object-fit:cover}
  .who{min-width:0;display:grid;gap:2px}
  .who h1{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
  .who p{margin:0}
  .head p.level{font-size:var(--fs-cap);color:var(--profile-accent, var(--text))}
  .bio{max-width:var(--measure)}
  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:var(--s2);margin:0}
  .stats div{padding:var(--s3);background:var(--surface-2)}
  .stats dt{font-size:var(--fs-cap);color:var(--w-56)}
  .stats dd{margin:0;font-family:var(--face-display);font-weight:800;font-size:var(--fs-h3);color:var(--ink)}
  .pinned h2{font-size:var(--fs-h2);margin-bottom:var(--s3)}
  .pinned-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:var(--s3)}
  .pinned-card{display:grid;gap:4px;min-width:0}
  .pinned-cover{display:block;aspect-ratio:2/3;overflow:hidden;background:var(--surface-2)}
  .pinned-cover img{width:100%;height:100%;object-fit:cover}
  .pinned-name{font-size:var(--fs-cap);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .pinned-card:hover .pinned-name{color:var(--profile-accent, var(--ink))}
  .steam-stats h2{font-size:var(--fs-h2)}
  .steam-persona{color:var(--w-56);font-size:var(--fs-meta);font-weight:400}
  .steam-link{display:inline-block;margin-top:var(--s2);font-size:var(--fs-cap);color:var(--profile-accent, var(--text))}
  .achievements h2{font-size:var(--fs-h2)}
  .ach-total{color:var(--accent);font-size:var(--fs-cap);font-weight:700}
  .ach-games{display:grid;gap:var(--s3);margin-top:var(--s3)}
  .ach-game{display:grid;gap:var(--s2);padding:var(--s3);background:var(--surface-2)}
  .ach-game-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s2);flex-wrap:wrap}
  .ach-game-head h3{margin:0;font-size:var(--fs-meta);color:var(--ink)}
  .ach-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .ach-bar{height:5px;background:var(--surface-3);overflow:hidden}
  .ach-bar span{display:block;height:100%;background:var(--accent)}
  .ach-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:var(--s2)}
  .ach-item{display:flex;align-items:center;gap:6px;min-width:0;font-size:var(--fs-cap);color:var(--text)}
  .ach-item img{width:40px;height:40px;flex:none;object-fit:contain;background:var(--paper)}
  .ach-item.is-locked{opacity:.45}
  .ach-item.is-locked img{filter:grayscale(1)}
  .ach-icon-blank{width:40px;height:40px;flex:none;display:grid;place-items:center;background:var(--paper);color:var(--w-56);font-family:var(--face-display);font-weight:800}
  .ach-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  @media (max-width:640px){
    .pinned-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  }
</style>
