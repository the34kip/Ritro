<script lang="ts">
  /** /m/chat/[id] — typed chat with one friend (GET/POST /api/launcher/chat/{user_id}),
   * full-screen messenger layout: header row, bubbles, fixed composer above the safe area. */
  import { onMount } from 'svelte';
  import { page } from '$app/state';
  import { api } from '$lib/api';

  type Msg = { id: number; from_me: boolean; body: string; created_at: number };
  let messages = $state<Msg[]>([]);
  let draft = $state('');
  let loading = $state(true);
  let sending = $state(false);
  let error = $state('');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let friendId = $derived(Number((page.params as any)?.id || 0));
  let friendName = $derived((page.url.searchParams.get('name') || 'دوست').toString());
  let friendInitial = $derived(friendName.trim().slice(0, 1).toUpperCase() || 'R');
  let logEl = $state<HTMLElement | null>(null);
  let timer: any = null;

  async function load(silent = false) {
    if (!currentUser || !friendId) { loading = false; return; }
    if (!silent) loading = true;
    try {
      const res = await api<{ messages: Msg[] }>(`/api/launcher/chat/${friendId}`);
      messages = res.messages ?? [];
      error = '';
      if (typeof window !== 'undefined') {
        queueMicrotask(() => logEl?.scrollTo({ top: logEl.scrollHeight }));
      }
    } catch (cause) {
      if (!silent) error = cause instanceof Error ? cause.message : 'پیام‌ها دریافت نشد';
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    load();
    timer = setInterval(() => { if (!sending) load(true); }, 5000);
    return () => clearInterval(timer);
  });

  async function send() {
    const text = draft.trim();
    if (!text || sending) return;
    sending = true; error = '';
    try {
      await api(`/api/launcher/chat/${friendId}`, { method: 'POST', body: JSON.stringify({ body: text }) });
      draft = '';
      await load(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پیام فرستاده نشد';
    } finally { sending = false; }
  }

  const timeFa = (unix: number) => {
    if (!unix) return '';
    try { return new Date(unix * 1000).toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' }); } catch { return ''; }
  };
</script>

<div class="m-chat-head">
  <a class="m-icon-btn" href="/m/friends" aria-label="بازگشت به دوستان">
    <img src="/assets/icons/pixel/arrow-right.png" width="20" height="20" alt="" />
  </a>
  <span class="m-avatar sm">{friendInitial}</span>
  <div class="m-row-info">
    <span class="m-name">{friendName}</span>
    <span class="m-meta">چت دوستانه</span>
  </div>
</div>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای چت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  {#if error}<p class="m-error" style="padding:10px 14px 0" role="alert">{error}</p>{/if}
  <div class="m-chat-log" bind:this={logEl}>
    {#if loading}
      <p class="m-muted">در حال خواندن پیام‌ها...</p>
    {:else if !messages.length}
      <p class="m-empty">هنوز پیامی نیست. اولین پیام را بفرست.</p>
    {:else}
      {#each messages as m (m.id)}
        <div class="m-bubble" class:me={m.from_me} class:them={!m.from_me}>
          {m.body}
          <div class="m-meta" style="margin-top:4px">{timeFa(m.created_at)}</div>
        </div>
      {/each}
    {/if}
  </div>

  <form class="m-composer" onsubmit={(e) => { e.preventDefault(); send(); }}>
    <input class="m-input" bind:value={draft} placeholder="پیامت را بنویس" maxlength="2000" aria-label="متن پیام" autocomplete="off" />
    <button class="m-btn" type="submit" disabled={sending || !draft.trim()} aria-label="فرستادن">
      <img src="/assets/icons/pixel/send.png" width="18" height="18" alt="" />
    </button>
  </form>
{/if}
