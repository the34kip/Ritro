<script lang="ts">
  /**
   * /m/friends — friends, requests, presence and invites from GET /api/launcher/social/state,
   * laid out after the Steam mobile friends list (avatar + presence dot + game row).
   * Friends can open chat (/m/chat/{user_id}), accept invites and see the virtual LAN info.
   */
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Person = { user_id: number; username?: string; display_name?: string; avatar?: string; status?: string; game_title?: string; zt_ip?: string };
  type Invite = { id: number; from: Person; title?: string; room_code?: string; network_id?: string; host_zt_ip?: string };

  let state = $state<any>(null);
  let loading = $state(true);
  let error = $state('');
  let ok = $state('');
  let busy = $state('');
  let code = $state('');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  function nameOf(p: Person): string {
    return String(p?.display_name || p?.username || 'کاربر');
  }
  function initial(p: Person): string {
    return nameOf(p).trim().slice(0, 1).toUpperCase() || 'R';
  }
  function unreadOf(p: Person): number {
    const map = state?.unread || {};
    return Number(map[String(p.user_id)] || 0);
  }
  const statusFa = (s?: string) => ({ online: 'آنلاین', playing: 'در حال بازی', away: 'غایب', offline: 'آفلاین' } as Record<string, string>)[String(s || 'offline')] || 'آفلاین';
  function dotClass(s?: string): string {
    if (s === 'playing') return 'm-dot play';
    if (s === 'online') return 'm-dot on';
    if (s === 'away') return 'm-dot away';
    return 'm-dot';
  }

  async function load() {
    if (!currentUser) { loading = false; return; }
    error = '';
    try {
      state = await api<any>('/api/launcher/social/state');
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست دوستان دریافت نشد';
    } finally {
      loading = false;
    }
  }
  onMount(load);

  async function addFriend() {
    const value = code.trim();
    if (!value || busy) return;
    busy = 'add'; error = ''; ok = '';
    try {
      await api('/api/launcher/friends/add', { method: 'POST', body: JSON.stringify({ code: value }) });
      code = ''; ok = 'درخواست دوستی فرستاده شد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'درخواست دوستی فرستاده نشد';
    } finally { busy = ''; }
  }

  async function respond(userId: number, accept: boolean) {
    if (busy) return;
    busy = 'r' + userId; error = ''; ok = '';
    try {
      await api('/api/launcher/friends/respond', { method: 'POST', body: JSON.stringify({ user_id: userId, accept }) });
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پاسخ ثبت نشد';
    } finally { busy = ''; }
  }

  async function removeFriend(userId: number) {
    if (busy) return;
    busy = 'd' + userId; error = ''; ok = '';
    try {
      await api('/api/launcher/friends/remove', { method: 'POST', body: JSON.stringify({ user_id: userId }) });
      ok = 'از دوستان حذف شد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف انجام نشد';
    } finally { busy = ''; }
  }

  async function respondInvite(id: number, accept: boolean) {
    if (busy) return;
    busy = 'i' + id; error = ''; ok = '';
    try {
      const res = await api<any>(`/api/launcher/invites/${id}/respond`, { method: 'POST', body: JSON.stringify({ accept }) });
      ok = accept ? 'دعوت پذیرفته شد' : 'دعوت رد شد';
      if (accept && res?.code) {
        if (browser) location.href = `/m/lan?party=${encodeURIComponent(res.code)}`;
        return;
      }
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پاسخ دعوت ثبت نشد';
    } finally { busy = ''; }
  }
</script>

<section class="m-header">
  <span class="m-eyebrow">جامعه</span>
  <h1 class="m-h1">دوستان</h1>
  <p class="m-sub">دوستانت را ببین، کد دوستی را وارد کن، درخواست‌ها را جواب بده و با دوستت چت کن.</p>
</section>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن دوستان و چت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  {#if error}<p class="m-error" style="padding:12px 14px 0" role="alert">{error}</p>{/if}
  {#if ok}<p class="m-ok" style="padding:12px 14px 0" role="status">{ok}</p>{/if}

  {#if state?.friend_code}
    <div class="m-sec">
      <div class="m-card">
        <label class="m-muted" for="friend-code">کد دوستی تو</label>
        <div class="m-row">
          <bdi dir="ltr" class="m-name">{state.friend_code}</bdi>
          <button class="m-btn small ghost" type="button" onclick={() => navigator.clipboard?.writeText(String(state.friend_code))}>کپی</button>
        </div>
      </div>
    </div>
  {/if}

  <div class="m-sec">
    <div class="m-card">
      <label class="m-muted" for="add-code">افزودن دوست با کد</label>
      <input id="add-code" class="m-input" bind:value={code} placeholder="کد دوستی دوستت را بزن" autocomplete="off" />
      <button class="m-btn" type="button" onclick={addFriend} disabled={busy === 'add' || !code.trim()}>فرستادن درخواست</button>
    </div>
  </div>

  {#if loading}
    <p class="m-muted" style="padding:0 14px">در حال خواندن دوستان...</p>
  {:else}
    {#if (state?.incoming || []).length}
      <section class="m-sec flush">
        <h2 class="m-sec-title" style="padding:0 14px">درخواست‌های رسیده</h2>
        <div class="m-list">
          {#each state.incoming as p (p.user_id)}
            <div class="m-person">
              <div class="m-person-info">
                <span class="m-avatar">{#if p.avatar}<img src={p.avatar} alt="" />{:else}{initial(p)}{/if}</span>
                <div><div class="m-name">{nameOf(p)}</div><div class="m-meta">@{p.username}</div></div>
              </div>
              <div class="m-actions">
                <button class="m-btn small" type="button" onclick={() => respond(p.user_id, true)} disabled={busy === 'r' + p.user_id}>قبول</button>
                <button class="m-btn small ghost" type="button" onclick={() => respond(p.user_id, false)} disabled={busy === 'r' + p.user_id}>رد</button>
              </div>
            </div>
          {/each}
        </div>
      </section>
    {/if}

    {#if (state?.invites || []).length}
      <section class="m-sec flush">
        <h2 class="m-sec-title" style="padding:0 14px">دعوت‌های بازی</h2>
        <div class="m-list">
          {#each state.invites as inv (inv.id)}
            <div class="m-card" style="margin:0">
              <div class="m-name">{nameOf(inv.from)} — {inv.title || 'دعوت به بازی'}</div>
              <div class="m-meta">شبکه: <bdi dir="ltr">{inv.network_id || '-'}</bdi> — IP میزبان: <bdi dir="ltr">{inv.host_zt_ip || '-'}</bdi></div>
              <div class="m-actions">
                <button class="m-btn small" type="button" onclick={() => respondInvite(inv.id, true)} disabled={busy === 'i' + inv.id}>قبول</button>
                <button class="m-btn small ghost" type="button" onclick={() => respondInvite(inv.id, false)} disabled={busy === 'i' + inv.id}>رد</button>
              </div>
            </div>
          {/each}
        </div>
      </section>
    {/if}

    {#if (state?.playing || []).length}
      <section class="m-sec flush">
        <h2 class="m-sec-title" style="padding:0 14px">در حال بازی</h2>
        <div class="m-list">
          {#each state.playing as p (p.user_id)}
            <div class="m-person">
              <div class="m-person-info">
                <span class="m-avatar">{#if p.avatar}<img src={p.avatar} alt="" />{:else}{initial(p)}{/if}</span>
                <div><div class="m-name">{nameOf(p)}</div><div class="m-meta">{p.game_title || 'در حال بازی'}</div></div>
              </div>
              <a class="m-btn small" href={`/m/chat/${p.user_id}?name=${encodeURIComponent(nameOf(p))}`}>چت</a>
            </div>
          {/each}
        </div>
      </section>
    {/if}

    <section class="m-sec flush">
      <h2 class="m-sec-title" style="padding:0 14px">همه دوستان</h2>
      {#if !(state?.friends || []).length}
        <p class="m-empty">هنوز دوستی نداری. کد دوستی‌ات را برای دوستت بفرست تا تو را اضافه کند.</p>
      {:else}
        <div class="m-list">
          {#each state.friends as p (p.user_id)}
            <div class="m-person">
              <div class="m-person-info">
                <span class="m-avatar">
                  {#if p.avatar}<img src={p.avatar} alt="" />{:else}{initial(p)}{/if}
                  <span class={dotClass(p.status)} style="position:absolute;bottom:0;left:0"></span>
                </span>
                <div>
                  <div class="m-name-row">
                    <span class="m-name">{nameOf(p)}</span>
                    {#if unreadOf(p) > 0}<span class="m-badge">{unreadOf(p)}</span>{/if}
                  </div>
                  <div class="m-meta">{statusFa(p.status)}{p.status === 'playing' && p.game_title ? ' — ' + p.game_title : ''}</div>
                </div>
              </div>
              <div class="m-actions">
                <a class="m-btn small" href={`/m/chat/${p.user_id}?name=${encodeURIComponent(nameOf(p))}`}>چت</a>
                <button class="m-btn small ghost" type="button" onclick={() => removeFriend(p.user_id)} disabled={busy === 'd' + p.user_id}>حذف</button>
              </div>
            </div>
          {/each}
        </div>
      {/if}
    </section>

    <div class="m-sec">
      <a class="m-btn ghost" href="/m/lan">
        <img src="/assets/icons/pixel/puzzle.png" width="18" height="18" alt="" />
        بازی با دوستان روی LAN مجازی
      </a>
    </div>
  {/if}
{/if}
