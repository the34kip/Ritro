<script lang="ts">
  /** /m/minecraft — the Minecraft entry from GET /api/mobile/minecraft (server env driven). */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';

  let info = $state<any>(null);
  let loading = $state(true);
  let error = $state('');

  onMount(async () => {
    try {
      info = await api<any>('/api/mobile/minecraft');
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت ماینکرفت دریافت نشد';
    } finally {
      loading = false;
    }
  });
</script>

<h1 class="m-title">ماینکرفت</h1>
<p class="m-sub">سرور و نسخه موبایل ماینکرفت. این بخش جدا از محتوای دانلود بازی های سایت است.</p>

{#if error}<p class="m-error" role="alert">{error}</p>{/if}
{#if loading}
  <p class="m-muted">در حال خواندن وضعیت سرور...</p>
{:else if info && info.enabled}
  <section class="m-card">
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
    <button class="m-btn" onclick={() => navigator.clipboard?.writeText(String(info.server_host))}>کپی آدرس سرور</button>
  </section>
{:else}
  <section class="m-card">
    <p class="m-empty">{info?.note || 'سرور ماینکرفت هنوز روی سرور تنظیم نشده؛ به زودی.'}</p>
  </section>
{/if}
