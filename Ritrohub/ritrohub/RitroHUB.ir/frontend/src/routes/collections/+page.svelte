<script lang="ts">
  /** /collections — release 110: browse public collections and make your own. */
  import Seo from '$lib/components/Seo.svelte';
  import { api, ApiError } from '$lib/api';
  import { faDate } from '$lib/dates';
  import { goto, invalidateAll } from '$app/navigation';
  import { breadcrumbLd } from '$lib/seo';

  let { data } = $props();
  let collections = $derived<any[]>(data.collections ?? []);
  let mine = $derived<any[]>(data.mine ?? []);
  let picker = $derived<any[]>(data.picker ?? []);
  let signedIn = $derived(Boolean(data.signedIn));
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');

  let name = $state('');
  let slug = $state('');
  let description = $state('');
  let selected = $state<number[]>([]);
  let busy = $state(false);
  let formError = $state('');
  let fieldError = $state<Record<string, string>>({});
  let notice = $state('');

  function toggle(id: number) {
    selected = selected.includes(id) ? selected.filter((value) => value !== id) : [...selected, id];
  }
  function listingUrl(item: any): string {
    return String(item?.url ?? `/downloads/${item?.slug ?? ''}`);
  }
  async function createCollection(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    formError = '';
    fieldError = {};
    notice = '';
    if (name.trim().length < 3) {
      fieldError = { name: 'اسم مجموعه باید حداقل ۳ حرف باشه.' };
      return;
    }
    busy = true;
    try {
      const result = await api<{ slug: string; message?: string; skipped?: number }>('/api/collections', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          slug: slug.trim(),
          description: description.trim(),
          listing_ids: selected
        })
      });
      notice = result.message || 'مجموعه ساخته شد.';
      await goto(`/collections/${encodeURIComponent(result.slug)}`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'مجموعه ساخته نشد؛ دوباره امتحان کن.';
      const field = cause instanceof ApiError ? cause.field : '';
      if (field) fieldError = { [field]: message };
      else formError = message;
    } finally {
      busy = false;
    }
  }
  async function removeCollection(item: any) {
    if (!confirm(`مجموعهٔ «${item.name}» حذف بشه؟`)) return;
    try {
      await api(`/api/collections/${encodeURIComponent(item.slug)}`, { method: 'DELETE' });
      await invalidateAll();
    } catch (cause) {
      formError = cause instanceof Error ? cause.message : 'حذف نشد.';
    }
  }
</script>

<Seo
  title="مجموعه‌های کاربران | ریتروهاب"
  description="مجموعه‌های عمومی بازی، مود و فارسی‌ساز که کاربران ریتروهاب ساخته‌اند؛ هر مجموعه چند آیتم تأییدشده را یک‌جا نشان می‌دهد."
  path="/collections"
  jsonld={breadcrumbLd([{ name: 'مجموعه‌ها', path: '/collections' }])}
  {locale}
/>

<section class="page-wrap collections-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / COLLECTIONS</span>
    <h1>مجموعه‌های کاربران</h1>
    <p class="lead">چند بازی، مود یا فارسی‌ساز تأییدشده رو مشتی کن و یه مجموعهٔ عمومی بساز؛ بقیه هم می‌تونن ببیننش.</p>
  </header>

  {#if signedIn}
    <section class="col-create" id="create">
      <h2>ساختن مجموعهٔ تازه</h2>
      <form class="col-form" onsubmit={createCollection}>
        <div class="field" class:has-error={Boolean(fieldError.name)}>
          <label for="col-name">اسم مجموعه</label>
          <input id="col-name" bind:value={name} maxlength="80" placeholder="مثلاً: فارسی‌سازهای رایگان" />
          {#if fieldError.name}<p class="field-error" role="alert">{fieldError.name}</p>{/if}
        </div>
        <div class="field" class:has-error={Boolean(fieldError.slug)}>
          <label for="col-slug">آدرس یکتا (اختیاری)</label>
          <input id="col-slug" bind:value={slug} maxlength="60" dir="ltr" placeholder="free-localizations" />
          {#if fieldError.slug}<p class="field-error" role="alert">{fieldError.slug}</p>{:else}<span class="hint">خالی بذاری، از روی اسم ساخته می‌شه</span>{/if}
        </div>
        <div class="field" class:has-error={Boolean(fieldError.description)}>
          <label for="col-desc">توضیح کوتاه (اختیاری)</label>
          <textarea id="col-desc" bind:value={description} rows="2" maxlength="300"></textarea>
          {#if fieldError.description}<p class="field-error" role="alert">{fieldError.description}</p>{/if}
        </div>
        <div class="field">
          <span class="pick-label">آیتم‌های مجموعه <small class="muted">({selected.length} انتخاب‌شده، حداکثر ۵۰)</small></span>
          {#if picker.length}
            <div class="pick-grid">
              {#each picker as item (item.id)}
                <label class="pick-item" class:is-on={selected.includes(Number(item.id))}>
                  <input type="checkbox" checked={selected.includes(Number(item.id))}
                         onchange={() => toggle(Number(item.id))} />
                  {#if item.cover}
                    <img src={item.cover} alt="" width="36" height="48" loading="lazy" decoding="async" />
                  {/if}
                  <span class="pick-text">
                    <bdi dir="auto">{item.title}</bdi>
                    <small class="muted">{item.kind_label}</small>
                  </span>
                </label>
              {/each}
            </div>
          {:else}
            <p class="muted">هیچ آیتم تأییدشده‌ای برای انتخاب نیست.</p>
          {/if}
          {#if fieldError.listing_ids}<p class="field-error" role="alert">{fieldError.listing_ids}</p>{/if}
        </div>
        {#if formError}<p class="error" role="alert">{formError}</p>{/if}
        {#if notice}<p class="success" role="status">{notice}</p>{/if}
        <div class="send-row">
          <button class="btn" type="submit" disabled={busy}>{busy ? 'داره ساخته می‌شه…' : 'ساختن مجموعه'}</button>
        </div>
      </form>
    </section>

    {#if mine.length}
      <section class="col-mine">
        <h2>مجموعه‌های خودم</h2>
        <ul class="col-rows">
          {#each mine as row (row.slug)}
            <li class="col-row">
              <a class="col-row-name" href={`/collections/${encodeURIComponent(row.slug)}`}>{row.name}</a>
              <span class="muted">{fa(Number(row.approved_count ?? row.items_count ?? 0))} آیتم</span>
              <button class="link danger" type="button" onclick={() => removeCollection(row)}>حذف</button>
            </li>
          {/each}
        </ul>
      </section>
    {/if}
  {:else}
    <section class="col-create col-signin">
      <h2>مجموعه می‌خوای بسازی؟</h2>
      <p class="muted">برای ساختن مجموعهٔ عمومی باید وارد حسابت بشی.</p>
      <a class="btn" href="/auth">ورود به حساب</a>
    </section>
  {/if}

  <section class="col-list" aria-labelledby="all-collections-title">
    <header class="section-head">
      <div class="titles"><span class="eyebrow">PUBLIC</span><h2 id="all-collections-title">همهٔ مجموعه‌ها</h2></div>
    </header>
    {#if collections.length}
      <div class="col-grid">
        {#each collections as row (row.slug)}
          <article class="col-card">
            <a class="col-card-link" href={`/collections/${encodeURIComponent(row.slug)}`}>
              <span class="col-covers">
                {#if row.covers?.length}
                  {#each row.covers.slice(0, 4) as cover, index (index)}
                    <img src={cover} alt="" loading="lazy" decoding="async" />
                  {/each}
                {:else}
                  <span class="col-empty">خالی</span>
                {/if}
              </span>
              <h3>{row.name}</h3>
              {#if row.description}<p class="muted col-desc">{row.description}</p>{/if}
              <span class="col-meta">
                <span>{fa(Number(row.items_count || 0))} آیتم</span>
                {#if row.owner?.username}
                  <span>· <bdi dir="auto">{row.owner.display_name || row.owner.username}</bdi></span>
                {/if}
              </span>
            </a>
          </article>
        {/each}
      </div>
    {:else}
      <p class="muted empty-col">هنوز مجموعه‌ای ساخته نشده. اولین نفر باش!</p>
    {/if}
  </section>
</section>

<style>
  .collections-page{display:grid;gap:var(--s5);padding-bottom:64px}
  .col-create{display:grid;gap:var(--s3);padding:var(--s4);background:var(--surface-2)}
  .col-create h2{margin:0;font-size:var(--fs-h3)}
  .col-form{display:grid;gap:var(--s3);max-width:860px}
  .field{display:grid;gap:4px}
  .field label,.pick-label{font-size:var(--fs-cap);color:var(--w-72)}
  .field-error{margin:0;font-size:var(--fs-cap);font-weight:700;color:var(--ink)}
  .hint{font-size:var(--fs-cap);color:var(--w-56)}
  .pick-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:6px;max-height:340px;overflow:auto;padding:2px}
  .pick-item{display:flex;align-items:center;gap:8px;padding:6px 8px;background:var(--paper);cursor:pointer;min-width:0}
  .pick-item.is-on{background:var(--surface-3)}
  .pick-item input{accent-color:var(--accent)}
  .pick-item img{width:36px;height:48px;object-fit:cover;flex:none}
  .pick-text{display:grid;min-width:0;font-size:var(--fs-cap)}
  .pick-text bdi{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--ink)}
  .send-row{display:flex}
  .col-rows{list-style:none;margin:0;padding:0;display:grid;gap:6px}
  .col-row{display:flex;align-items:center;gap:12px;padding:8px 12px;background:var(--surface-2)}
  .col-row-name{color:var(--ink);font-weight:700}
  .col-row-name:hover{color:var(--accent)}
  .link.danger{color:var(--w-56);font-size:var(--fs-cap)}
  .link.danger:hover{color:var(--ink)}
  .col-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:var(--s3)}
  .col-card{background:var(--surface-2)}
  .col-card:hover{background:var(--surface-3)}
  .col-card-link{display:grid;gap:8px;padding:var(--s3)}
  .col-covers{display:grid;grid-template-columns:repeat(4,1fr);gap:2px;aspect-ratio:16/9;background:var(--paper);overflow:hidden}
  .col-covers img{width:100%;height:100%;object-fit:cover}
  .col-empty{grid-column:1/-1;display:grid;place-items:center;color:var(--w-38);font-size:var(--fs-cap)}
  .col-card h3{margin:0;font-size:var(--fs-meta)}
  .col-desc{margin:0;font-size:var(--fs-cap);line-height:1.8;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .col-meta{font-size:11px;color:var(--w-56)}
  .empty-col{padding:var(--s4);background:var(--surface-2)}
</style>
