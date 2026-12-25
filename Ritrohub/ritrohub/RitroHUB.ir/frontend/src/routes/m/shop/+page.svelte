<script lang="ts">
  /**
   * /m/shop — Ritro Point (RP) shop on mobile, laid out after the Steam mobile store:
   * header block, wallet card, filter chips, featured hero, 2-column item cards, purchases
   * with the admin-approved refund request and the refund policy.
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
  let kindFilter = $state('all');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  const KIND_FA: Record<string, string> = {
    profile_background: 'پس‌زمینه پروفایل', profile_background_animated: 'پس‌زمینه متحرک',
    avatar_frame: 'قاب آواتار', badge: 'نشان', showcase: 'ویترین پروفایل', avatar_animated: 'آواتار متحرک'
  };
  const RARITY_FA: Record<string, string> = { common: 'معمولی', rare: 'کمیاب', epic: 'حماسی', legendary: 'افسانه‌ای' };
  const STATUS_FA: Record<string, string> = { active: 'فعال', refund_pending: 'در انتظار تایید بازگشت', refunded: 'بازگشت داده شده', refund_denied: 'بازگشت رد شده' };
  const ICON_BY_KIND: Record<string, string> = {
    profile_background: 'image', profile_background_animated: 'image', avatar_frame: 'user',
    badge: 'star', showcase: 'library', avatar_animated: 'user'
  };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');
  const kindLabel = (k: string) => KIND_FA[k] || k || 'کالا';
  const rarityLabel = (r: string) => RARITY_FA[r] || r || 'معمولی';
  const iconOf = (k: string) => ICON_BY_KIND[k] || 'star';

  let kinds = $derived(Array.from(new Set(items.map((i) => String(i.kind || 'cosmetic')))));
  let filtered = $derived(items.filter((i) => kindFilter === 'all' || String(i.kind) === kindFilter));
  let featured = $derived(filtered[0] || null);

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

<section class="m-header">
  <span class="m-eyebrow">فروشگاه</span>
  <h1 class="m-h1">فروشگاه RP</h1>
  <p class="m-sub">کازمتیک‌ها و پس‌زمینه‌های دست‌ساز با Ritro Point. قیمت‌ها سمت سرور است و خرید از موجودی کیف RP کم می‌شود.</p>
</section>

{#if error}<p class="m-error" style="padding:12px 14px 0" role="alert">{error}</p>{/if}
{#if ok}<p class="m-ok" style="padding:12px 14px 0" role="status">{ok}</p>{/if}

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن کیف RP و خرید کردن وارد شو. فهرست کالاها برای همه باز است.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else if wallet}
  <div class="m-sec">
    <div class="m-card">
      <div class="m-row">
        <span class="m-muted">موجودی کیف RP</span>
        <span class="m-price">{fa(wallet.balance_rp)} RP</span>
      </div>
      <p class="m-muted">۱ RP پایه: {fa(wallet.rp_base_toman)} تومان — شارژ ریالی در نسخه بعد وصل می‌شود.</p>
    </div>
  </div>
{/if}

{#if loading}
  <p class="m-muted" style="padding:16px 14px 0">در حال خواندن فروشگاه...</p>
{:else if items.length}
  {#if kinds.length > 1}
    <div class="m-chip-row" aria-label="فیلتر نوع کالا">
      <button class="m-chip" class:on={kindFilter === 'all'} type="button" onclick={() => (kindFilter = 'all')}>همه</button>
      {#each kinds as kind (kind)}
        <button class="m-chip" class:on={kindFilter === kind} type="button" onclick={() => (kindFilter = kind)}>{kindLabel(kind)}</button>
      {/each}
    </div>
  {/if}

  {#if featured}
    <section class="m-sec">
      <div class="m-hero">
        <div>
          <span class="m-eyebrow">پیشنهاد فروشگاه · {rarityLabel(featured.rarity)}</span>
          <h2 class="m-hero-title">{featured.name}</h2>
          <p class="m-hero-desc">{featured.description || kindLabel(featured.kind)}</p>
        </div>
        <div class="m-hero-foot">
          <span class="m-price">{fa(featured.price_rp)} RP</span>
          <div class="m-hero-actions">
            {#if featured.owned}
              <span class="m-badge">داریدش</span>
            {:else}
              <button class="m-btn small" type="button" onclick={() => { selected = featured; error = ''; ok = ''; }}
                      disabled={!currentUser}>
                {currentUser ? 'خرید با RP' : 'برای خرید وارد شو'}
              </button>
            {/if}
          </div>
        </div>
      </div>
      {#if selected?.key === featured.key && !featured.owned}
        <div class="m-card">
          <p class="m-sub">خرید «{featured.name}» با {fa(featured.price_rp)} RP از کیف پول؟</p>
          <div class="m-actions">
            <button class="m-btn small" type="button" onclick={() => buy(featured)} disabled={busy === 'buy'}>تایید و خرید</button>
            <button class="m-btn small ghost" type="button" onclick={() => (selected = null)} disabled={busy === 'buy'}>لغو</button>
          </div>
        </div>
      {/if}
    </section>
  {/if}

  <div class="m-item-grid">
    {#each filtered as item (item.key)}
      <div class="m-item-card">
        <div class="m-item-art">
          <img src={`/assets/icons/pixel/${iconOf(item.kind)}.png`} width="42" height="42" alt="" />
        </div>
        <div class="m-item-body">
          <span class="m-item-name">{item.name}</span>
          <span class="m-item-meta">{kindLabel(item.kind)} · {rarityLabel(item.rarity)}</span>
          <span class="m-item-price">{fa(item.price_rp)} RP</span>
          {#if item.owned}
            <span class="m-badge" style="width:max-content">داریدش</span>
          {:else if selected?.key === item.key}
            <div class="m-actions">
              <button class="m-btn small" type="button" onclick={() => buy(item)} disabled={busy === 'buy'}>تایید</button>
              <button class="m-btn small ghost" type="button" onclick={() => (selected = null)} disabled={busy === 'buy'}>لغو</button>
            </div>
          {:else}
            <button class="m-btn small ghost" type="button" onclick={() => { selected = item; error = ''; ok = ''; }}
                    disabled={!currentUser}>
              {currentUser ? 'خرید با RP' : 'برای خرید وارد شو'}
            </button>
          {/if}
        </div>
      </div>
    {/each}
  </div>
{:else}
  <p class="m-empty">الان کالایی در فروشگاه نیست.</p>
{/if}

{#if currentUser && purchases.length}
  <section class="m-sec">
    <h2 class="m-sec-title">خریدهای من</h2>
    <div class="m-list" style="margin:0">
      {#each purchases as p (p.id)}
        <div class="m-card" style="margin:0">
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
                <button class="m-btn small" type="button" onclick={() => requestRefund(p)} disabled={busy === 'refund' + p.id || refundReason.trim().length < 2}>فرستادن درخواست</button>
                <button class="m-btn small ghost" type="button" onclick={() => { refundFor = null; refundReason = ''; }}>لغو</button>
              </div>
            {:else}
              <button class="m-btn small ghost" type="button" onclick={() => { refundFor = p.id; refundReason = ''; }}>درخواست بازگشت</button>
            {/if}
          {/if}
        </div>
      {/each}
    </div>
  </section>
{/if}

{#if policy}
  <section class="m-sec">
    <div class="m-card">
      <h2 class="m-h2">سیاست بازگشت خرید</h2>
      <p class="m-sub">{policy.policy_fa}</p>
      {#if policy.packs?.length}
        <div class="m-divider"></div>
        <div class="m-muted">بسته‌های RP:</div>
        <div class="m-pill-row">
          {#each policy.packs as pack}
            <span class="m-pill"><bdi dir="ltr">{fa(pack.rp)} RP</bdi> — {fa(pack.toman)} تومان</span>
          {/each}
        </div>
      {/if}
    </div>
  </section>
{/if}
