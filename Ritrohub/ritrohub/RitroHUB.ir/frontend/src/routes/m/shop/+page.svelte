<script lang="ts">
  /**
   * /m/shop — Ritro Point (RP) shop on mobile: items, wallet, purchase with RP,
   * purchase history with the admin-approved refund request, and the refund policy.
   * Prices come from the server only; nothing is calculated or sent from the client.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Item = { id: number; key: string; name: string; description: string; kind: string; rarity: string; price_rp: number; owned?: boolean; fair_band?: { min_rp: number; max_rp: number } };
  type Purchase = { id: number; item_key: string; item_name: string; price_rp: number; status: string; can_request_refund?: boolean; refund?: any };
  let items = $state<Item[]>([]);
  let policy = $state<any>(null);
  let wallet = $state<any>(null);
  let purchases = $state<Purchase[]>([]);
  let loading = $state(true);
  let error = $state('');
  let ok = $state('');
  let busy = $state('');
  let selected = $state<Item | null>(null);
  let refundFor = $state<number | null>(null);
  let refundReason = $state('');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  const KIND_FA: Record<string, string> = {
    profile_background: 'پس زمینه پروفایل', profile_background_animated: 'پس زمینه متحرک',
    avatar_frame: 'قاب آواتار', badge: 'نشان', showcase: 'ویترین پروفایل', avatar_animated: 'آواتار متحرک'
  };
  const RARITY_FA: Record<string, string> = { common: 'معمولی', rare: 'کمیاب', epic: 'حماسی', legendary: 'افسانه ای' };
  const STATUS_FA: Record<string, string> = { active: 'فعال', refund_pending: 'در انتظار تایید بازگشت', refunded: 'بازگشت داده شده', refund_denied: 'بازگشت رد شده' };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  function newKey(): string {
    try { return crypto.randomUUID(); } catch { return 'm-' + Date.now() + '-' + Math.random().toString(16).slice(2, 10); }
  }

  async function load() {
    loading = true; error = '';
    try {
      const [list, pol] = await Promise.all([
        api<{ items: Item[] }>('/api/shop/items'),
        api<any>('/api/shop/refund-policy')
      ]);
      items = list.items ?? [];
      policy = pol;
      if (currentUser) {
        const [w, p] = await Promise.all([
          api<any>('/api/shop/wallet').catch(() => null),
          api<{ items: Purchase[] }>('/api/shop/purchases').catch(() => ({ items: [] }))
        ]);
        wallet = w;
        purchases = p.items ?? [];
      }
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فروشگاه دریافت نشد';
    } finally { loading = false; }
  }
  onMount(load);

  async function buy(item: Item) {
    if (busy) return;
    busy = 'buy'; error = ''; ok = '';
    try {
      const res = await api<any>('/api/shop/buy', {
        method: 'POST',
        body: JSON.stringify({ item_key: item.key, idempotency_key: newKey() })
      });
      ok = res?.message || 'خرید انجام شد';
      selected = null;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'خرید انجام نشد';
    } finally { busy = ''; }
  }

  async function requestRefund(purchase: Purchase) {
    const reason = refundReason.trim();
    if (busy || reason.length < 2) return;
    busy = 'refund' + purchase.id; error = ''; ok = '';
    try {
      const res = await api<any>(`/api/shop/purchases/${purchase.id}/refund`, {
        method: 'POST', body: JSON.stringify({ reason })
      });
      ok = res?.message || 'درخواست بازگشت ثبت شد';
      refundFor = null; refundReason = '';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'درخواست بازگشت ثبت نشد';
    } finally { busy = ''; }
  }
</script>

<h1 class="m-title">فروشگاه RP</h1>
<p class="m-sub">کازمتیک ها و پس زمینه های دست ساز با Ritro Point. قیمت ها سمت سرور است و خرید از موجودی کیف RP کم می شود.</p>

{#if error}<p class="m-error" role="alert">{error}</p>{/if}
{#if ok}<p class="m-ok" role="status">{ok}</p>{/if}

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن کیف RP و خرید کردن وارد شو. فهرست کالاها برای همه باز است.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else if wallet}
  <section class="m-card">
    <div class="m-row">
      <span class="m-muted">موجودی کیف RP</span>
      <span class="m-price">{fa(wallet.balance_rp)} RP</span>
    </div>
    <p class="m-muted">۱ RP پایه: {fa(wallet.rp_base_toman)} تومان — شارژ ریالی در نسخه بعد وصل می شود.</p>
  </section>
{/if}

{#if loading}
  <p class="m-muted">در حال خواندن فروشگاه...</p>
{:else if items.length}
  <h2 class="m-section-title">کالاها</h2>
  <div class="m-list">
    {#each items as item (item.key)}
      <div class="m-card">
        <div class="m-row">
          <div>
            <div class="m-name">{item.name}</div>
            <div class="m-meta">{KIND_FA[item.kind] || item.kind} — {RARITY_FA[item.rarity] || item.rarity}</div>
          </div>
          <span class="m-price">{fa(item.price_rp)} RP</span>
        </div>
        {#if item.description}<p class="m-sub" style="font-size:12.5px">{item.description}</p>{/if}
        {#if item.owned}
          <span class="m-badge">داریدش</span>
        {:else if selected?.key === item.key}
          <p class="m-sub">خرید «{item.name}» با {fa(item.price_rp)} RP از کیف پول؟</p>
          <div class="m-actions">
            <button class="m-btn small" onclick={() => buy(item)} disabled={busy === 'buy'}>تایید و خرید</button>
            <button class="m-btn small ghost" onclick={() => (selected = null)} disabled={busy === 'buy'}>لغو</button>
          </div>
        {:else}
          <button class="m-btn small ghost" onclick={() => { selected = item; error = ''; ok = ''; }}
                  disabled={!currentUser}>
            {currentUser ? 'خرید با RP' : 'برای خرید وارد شو'}
          </button>
        {/if}
      </div>
    {/each}
  </div>
{:else}
  <p class="m-empty">الان کالایی در فروشگاه نیست.</p>
{/if}

{#if currentUser && purchases.length}
  <h2 class="m-section-title">خریدهای من</h2>
  <div class="m-list">
    {#each purchases as p (p.id)}
      <div class="m-card">
        <div class="m-row">
          <div>
            <div class="m-name">{p.item_name || p.item_key}</div>
            <div class="m-meta">{STATUS_FA[p.status] || p.status} — {fa(p.price_rp)} RP</div>
          </div>
        </div>
        {#if p.can_request_refund && p.status === 'active'}
          {#if refundFor === p.id}
            <textarea class="m-textarea" bind:value={refundReason} maxlength="500"
                      placeholder="دلیل درخواست بازگشت (حداقل ۲ حرف)"></textarea>
            <div class="m-actions">
              <button class="m-btn small" onclick={() => requestRefund(p)} disabled={busy === 'refund' + p.id || refundReason.trim().length < 2}>فرستادن درخواست</button>
              <button class="m-btn small ghost" onclick={() => { refundFor = null; refundReason = ''; }}>لغو</button>
            </div>
          {:else}
            <button class="m-btn small ghost" onclick={() => { refundFor = p.id; refundReason = ''; }}>درخواست بازگشت</button>
          {/if}
        {/if}
      </div>
    {/each}
  </div>
{/if}

{#if policy}
  <section class="m-card">
    <h2 class="m-title" style="font-size:16px">سیاست بازگشت خرید</h2>
    <p class="m-sub">{policy.policy_fa}</p>
    {#if policy.packs?.length}
      <div class="m-divider"></div>
      <div class="m-muted">بسته های RP:</div>
      <div class="m-pill-row">
        {#each policy.packs as pack}
          <span class="m-pill"><bdi dir="ltr">{fa(pack.rp)} RP</bdi> — {fa(pack.toman)} تومان</span>
        {/each}
      </div>
    {/if}
  </section>
{/if}
