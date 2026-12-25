<script lang="ts">
  /** /m/chat/[id] — typed chat with one friend (GET/POST /api/launcher/chat/{user_id}). */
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
      if (!silent) error = cause instanceof Error ? cause.message : 'پیام ها دریافت نشد';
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

<div class="m-row">
  <a class="m-btn small ghost" href="/m/friends">بازگشت</a>
  <h1 class="m-title" style="font-size:18px">چت با {friendName}</h1>
</div>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای چت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  {#if error}<p class="m-error" role="alert">{error}</p>{/if}
  <section class="m-card">
    <div class="m-chat-log" bind:this={logEl}>
      {#if loading}
        <p class="m-muted">در حال خواندن پیام ها...</p>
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
    <div class="m-chat-form">
      <input class="m-input" bind:value={draft} placeholder="پیامت را بنویس" maxlength="2000"
             onkeydown={(e) => { if (e.key === 'Enter') send(); }} />
      <button class="m-btn" onclick={send} disabled={sending || !draft.trim()}>فرستادن</button>
    </div>
  </section>
{/if}
