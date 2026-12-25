<script lang="ts">
  /**
   * /m/lan — play with friends over the virtual LAN: invites from the social state,
   * join/see a party by code, and report this device's LAN details (POST /api/launcher/lan).
   * The phone does not bundle ZeroTier; the note says plainly that the game connection
   * uses the virtual network joined on the PC/router, while invites/party/chat/voice work here.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  let state = $state<any>(null);
  let party = $state<any>(null);
  let partyCode = $state('');
  let loading = $state(true);
  let error = $state('');
  let ok = $state('');
  let busy = $state('');
  let lan = $state({ network_id: '', ip: '', cidr: '', broadcast: '' });
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  async function loadState() {
    if (!currentUser) { loading = false; return; }
    try {
      state = await api<any>('/api/launcher/social/state');
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت شبکه دریافت نشد';
    } finally { loading = false; }
  }

  async function loadParty(code: string, silent = false) {
    if (!code || !currentUser) return;
    try {
      party = await api<any>(`/api/launcher/party/${encodeURIComponent(code)}`);
    } catch (cause) {
      if (!silent) error = cause instanceof Error ? cause.message : 'وضعیت اتاق دریافت نشد';
    }
  }

  onMount(() => {
    const code = page.url.searchParams.get('party') || '';
    if (code) partyCode = code;
    loadState().finally(() => { if (partyCode) loadParty(partyCode); });
  });

  async function joinParty() {
    const code = partyCode.trim();
    if (!code || busy) return;
    busy = 'join'; error = ''; ok = '';
    try {
      await api('/api/launcher/party/join', { method: 'POST', body: JSON.stringify({ code }) });
      ok = 'به اتاق پیوستی';
      await loadParty(code);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پیوستن به اتاق انجام نشد';
    } finally { busy = ''; }
  }

  async function leaveParty() {
    if (busy) return;
    busy = 'leave'; error = ''; ok = '';
    try {
      await api('/api/launcher/party/leave', { method: 'POST', body: JSON.stringify({ code: party?.code || partyCode }) });
      party = null; ok = 'از اتاق خارج شدی';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'خروج از اتاق انجام نشد';
    } finally { busy = ''; }
  }

  async function reportLan() {
    if (busy) return;
    busy = 'lan'; error = ''; ok = '';
    try {
      await api('/api/launcher/lan', { method: 'POST', body: JSON.stringify(lan) });
      ok = 'اطلاعات شبکه ثبت شد';
      await loadState();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ثبت شبکه انجام نشد';
    } finally { busy = ''; }
  }

  async function respondInvite(id: number, accept: boolean) {
    if (busy) return;
    busy = 'i' + id; error = ''; ok = '';
    try {
      const res = await api<any>(`/api/launcher/invites/${id}/respond`, { method: 'POST', body: JSON.stringify({ accept }) });
      ok = accept ? 'دعوت پذیرفته شد' : 'دعوت رد شد';
      if (accept && res?.code) { partyCode = res.code; await loadParty(res.code); }
      await loadState();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پاسخ دعوت ثبت نشد';
    } finally { busy = ''; }
  }
</script>

<h1 class="m-title">LAN مجازی</h1>
<p class="m-sub">بازی با دوستان روی شبکه مجازی: دعوت ها، اتاق بازی و گزارش شبکه این دستگاه. صدا و چت روی همین سرور ریترو است.</p>
<p class="m-sub">یادداشت: اتصال خود بازی روی گوشی از راه شبکه مجازی است که روی کامپیوتر یا روتر عضو شده باشد؛ روی موبایل دوستان، دعوت، چت، صدا و وضعیت اتاق در دسترس است.</p>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن دعوت ها و اتاق بازی وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  {#if error}<p class="m-error" role="alert">{error}</p>{/if}
  {#if ok}<p class="m-ok" role="status">{ok}</p>{/if}

  <section class="m-card">
    <label class="m-muted" for="party-code">کد اتاق بازی</label>
    <div class="m-row">
      <input id="party-code" class="m-input" bind:value={partyCode} placeholder="کد اتاق" autocomplete="off" />
    </div>
    <div class="m-actions">
      <button class="m-btn small" onclick={joinParty} disabled={busy === 'join' || !partyCode.trim()}>پیوستن به اتاق</button>
      <button class="m-btn small ghost" onclick={() => loadParty(partyCode.trim())} disabled={!partyCode.trim()}>دیدن وضعیت</button>
      {#if party}<button class="m-btn small ghost" onclick={leaveParty} disabled={busy === 'leave'}>خروج از اتاق</button>{/if}
    </div>
    {#if party}
      <div class="m-divider"></div>
      <div class="m-name">{party.title || 'اتاق بازی'} <bdi dir="ltr">({party.code || partyCode})</bdi></div>
      {#if party.host}<div class="m-meta">میزبان: {party.host.display_name || party.host.username || 'کاربر'}</div>{/if}
      {#if party.members?.length}
        <div class="m-meta">اعضا: {party.members.map((m: any) => m.display_name || m.username || 'کاربر').join('، ')}</div>
      {/if}
      {#if party.network_id}<div class="m-meta">شبکه: <bdi dir="ltr">{party.network_id}</bdi></div>{/if}
      {#if party.voice_room}<div class="m-meta">اتاق صدا: <bdi dir="ltr">{party.voice_room}</bdi></div>{/if}
    {/if}
  </section>

  {#if loading}
    <p class="m-muted">در حال خواندن دعوت ها...</p>
  {:else if (state?.invites || []).length}
    <h2 class="m-section-title">دعوت های رسیده</h2>
    <div class="m-list">
      {#each state.invites as inv (inv.id)}
        <div class="m-card">
          <div class="m-name">{inv.from?.display_name || inv.from?.username || 'دوست'} — {inv.title || 'دعوت به بازی'}</div>
          <div class="m-meta">شبکه: <bdi dir="ltr">{inv.network_id || '-'}</bdi> — IP میزبان: <bdi dir="ltr">{inv.host_zt_ip || '-'}</bdi></div>
          <div class="m-actions">
            <button class="m-btn small" onclick={() => respondInvite(inv.id, true)} disabled={busy === 'i' + inv.id}>قبول</button>
            <button class="m-btn small ghost" onclick={() => respondInvite(inv.id, false)} disabled={busy === 'i' + inv.id}>رد</button>
          </div>
        </div>
      {/each}
    </div>
  {:else}
    <p class="m-empty">الان دعوتی نداری.</p>
  {/if}

  <section class="m-card">
    <h2 class="m-title" style="font-size:16px">گزارش شبکه این دستگاه</h2>
    <p class="m-sub">اگر این دستگاه روی شبکه مجازی است، اطلاعاتش را اینجا ثبت کن تا دوستانت ببینند.</p>
    <input class="m-input" bind:value={lan.network_id} placeholder="شناسه شبکه (network id)" />
    <input class="m-input" bind:value={lan.ip} placeholder="IP شبکه مجازی" dir="ltr" />
    <input class="m-input" bind:value={lan.broadcast} placeholder="آدرس broadcast" dir="ltr" />
    <button class="m-btn" onclick={reportLan} disabled={busy === 'lan'}>ثبت اطلاعات شبکه</button>
  </section>
{/if}
