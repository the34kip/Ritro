<script lang="ts">
  /** /m/minecraft — the Minecraft entry from GET /api/mobile/minecraft (server env driven). */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';

  let info = $state<any>(null);
  let loading = $state(true);
  let error = $state('');
  let copied = $state(false);

  onMount(async () => {
    try {
      info = await api<any>('/api/mobile/minecraft');
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت ماینکرفت دریافت نشد';
    } finally {
      loading = false;
    }
  });

  async function copyAddress() {
    if (!info) return;
    const addr = `${info.server_host || ''}${info.server_port ? ':' + info.server_port : ''}`;
    try { await navigator.clipboard?.writeText(addr); copied = true; setTimeout(() => (copied = false), 1600); } catch {}
  }
</script>

<section class="m-header">
  <span class="m-eyebrow">بازی</span>
  <h1 class="m-h1">ماینکرفت</h1>
  <p class="m-sub">سرور و نسخه موبایل ماینکرفت. این بخش جدا از محتوای دانلود بازی‌های سایت است.</p>
</section>

{#if error}<p class="m-error" style="padding:12px 14px 0" role="alert">{error}</p>{/if}

{#if loading}
  <p class="m-muted" style="padding:16px 14px 0">در حال خواندن وضعیت سرور...</p>
{:else if info && info.enabled}
  <section class="m-sec">
    <div class="m-game-hero">
      <img class="px" src="/assets/icons/pixel/gamepad.png" width="64" height="64" alt="" />
    </div>
    <div class="m-card" style="margin:0">
      <div class="m-row">
        <span class="m-muted">آدرس سرور</span>
        <bdi dir="ltr" class="m-name">{info.server_host}{info.server_port ? ':' + info.server_port : ''}</bdi>
      </div>
      {#if info.server_version}
        <div class="m-row">
          <span class="m-muted">نسخه</span>
          <bdi dir="ltr" class="m-name">{info.server_version}</bdi>
        </div>
      {/if}
      <button class="m-btn" type="button" onclick={copyAddress}>{copied ? 'کپی شد' : 'کپی آدرس سرور'}</button>
    </div>
  </section>
{:else}
  <section class="m-sec">
    <div class="m-card" style="margin:0">
      <p class="m-empty">{info?.note || 'سرور ماینکرفت هنوز روی سرور تنظیم نشده؛ به زودی.'}</p>
    </div>
  </section>
{/if}
