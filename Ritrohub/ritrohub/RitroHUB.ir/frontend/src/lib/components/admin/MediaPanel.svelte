<script lang="ts">
  /**
   * /admin/media — the media gallery (release33).
   *
   * A small library for the people who run the site: upload a few pictures, get a link for
   * each, keep a list of what is already there. Every file lands in the site's own
   * /data/uploads/gallery/<hash>.<ext>, the same public path listing images and the brand
   * logo use, so the link can be pasted straight into a listing's image field, an ad or a
   * guide. png / jpg / webp / gif, 5 MB each; the same file twice keeps one copy.
   *
   * The server asks the `manage_ads` capability on all three calls, so this page is only
   * reachable while the account has it (admin and owner by default).
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';
  
  type MediaItem = {
    name: string; url: string; bytes: number; size_label: string;
    width: number; height: number; created_at: string;
  };

  let items = $state<MediaItem[]>([]);
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let uploading = $state(0);
  let busyName = $state('');
  let copiedName = $state('');
  let copyTimer: ReturnType<typeof setTimeout> | undefined;
  let maxBytes = $state(5 * 1024 * 1024);
  let dragOn = $state(false);
  const faNum = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  let allowed = $derived(Boolean(panel.data?.capabilities?.ads));

  function stamp(iso: string): string {
    if (!iso) return '—';
    try {
      return new Intl.DateTimeFormat('fa-IR', { year: 'numeric', month: 'long', day: 'numeric' }).format(new Date(iso));
    } catch { return '—'; }
  }

  async function load() {
    loading = true; error = '';
    try {
      const payload = await api<{ items: MediaItem[]; max_bytes: number }>('/api/admin/media');
      items = payload.items ?? [];
      maxBytes = Number(payload.max_bytes || maxBytes);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست گالری نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  onMount(() => { loadPanel(); load(); });

  /** One upload at a time, so the progress line stays honest on a slow connection. */
  async function uploadFiles(list: FileList | null) {
    if (!list || !list.length) return;
    const files = Array.from(list);
    error = ''; notice = '';
    const added: string[] = [];
    for (const file of files) {
      if (file.size > maxBytes) {
        error = `«${file.name}» از ${faNum(Math.round(maxBytes / (1024 * 1024)))} مگابایت بزرگ‌تره`;
        continue;
      }
      uploading += 1;
      try {
        const body = new FormData();
        body.append('file', file);
        const result = await api<MediaItem & { ok: boolean }>('/api/admin/media', { method: 'POST', body });
        added.push(result.name);
      } catch (cause) {
        error = cause instanceof Error ? cause.message : 'بارگذاری نشد؛ یه بار دیگه بزن';
      } finally {
        uploading = Math.max(0, uploading - 1);
      }
    }
    if (added.length) {
      notice = added.length === 1 ? 'تصویر بارگذاری شد.' : `${faNum(added.length)} تصویر بارگذاری شد.`;
      await load();
    }
  }

  function onPick(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    uploadFiles(input.files);
    input.value = '';
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    dragOn = false;
    uploadFiles(event.dataTransfer?.files ?? null);
  }

  async function copyLink(item: MediaItem) {
    const link = `${typeof location === 'undefined' ? '' : location.origin}${item.url}`;
    try {
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(link);
      else {
        const area = document.createElement('textarea');
        area.value = link; area.style.position = 'fixed'; area.style.top = '-1000px';
        document.body.appendChild(area); area.select(); document.execCommand('copy');
        document.body.removeChild(area);
      }
      copiedName = item.name;
      if (copyTimer) clearTimeout(copyTimer);
      copyTimer = setTimeout(() => (copiedName = ''), 2400);
      notice = 'لینک کپی شد؛ همون‌جا که می‌خوای بچسبونش';
    } catch {
      error = 'کپی خودکار نشد؛ متن رو از کادر پایین خودت کپی کن';
    }
  }

  type OrphanStats = {
    dry_run: boolean; orphan_count: number; orphan_bytes: number; deleted_count: number;
    deleted_bytes: number; checked: number; kept_referenced: number; kept_recent: number;
    failed: number; orphans: { path: string; bytes: number; age_hours: number }[];
  };
  let orphanBusy = $state(false);
  let orphanPreview = $state<OrphanStats | null>(null);
  let orphanNotice = $state('');
  const mbLabel = (bytes: number) => `${(Number(bytes || 0) / (1024 * 1024)).toFixed(1)} MB`;

  /** Release 101: first a dry-run preview, then (after confirm) delete the orphan files. */
  async function orphanSweep(dry: boolean) {
    if (!dry && orphanPreview && !confirm(`${faNum(orphanPreview.orphan_count)} فایل بی‌استفاده حذف بشن؟ این کار برگشت‌پذیر نیست.`)) return;
    orphanBusy = true; error = ''; orphanNotice = '';
    try {
      const stats = await api<OrphanStats>(`/api/admin/media/orphans/cleanup?dry_run=${dry ? 'true' : 'false'}`, { method: 'POST' });
      if (dry) {
        orphanPreview = stats;
        orphanNotice = stats.orphan_count
          ? `${faNum(stats.orphan_count)} فایل بی‌استفاده پیدا شد (${mbLabel(stats.orphan_bytes)}).`
          : 'فایل بی‌استفاده‌ای پیدا نشد.';
      } else {
        orphanNotice = `${faNum(stats.deleted_count)} فایل حذف شد (${mbLabel(stats.deleted_bytes)}).`;
        orphanPreview = { ...stats, orphan_count: 0, orphan_bytes: 0 };
        await load();
      }
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پاک‌سازی انجام نشد؛ یه بار دیگه بزن';
    } finally {
      orphanBusy = false;
    }
  }

  async function remove(item: MediaItem) {
    if (busyName) return;
    if (!confirm(`تصویر «${item.name}» از گالری حذف بشه؟ لینکی که جای دیگه گذاشتی هم خراب می‌شه.`)) return;
    busyName = item.name; error = ''; notice = '';
    try {
      await api(`/api/admin/media/${encodeURIComponent(item.name)}`, { method: 'DELETE' });
      items = items.filter((row) => row.name !== item.name);
      notice = 'تصویر حذف شد.';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف نشد؛ یه بار دیگه بزن';
    } finally {
      busyName = '';
    }
  }
</script>

<div class="admin-panel">

  {#if !allowed && panel.data}
    <p class="notice">این بخش برای حساب تو باز نیست؛ با حساب ادمین یا مالک بیا.</p>
  {:else}
    <div class="upload-bar dl-card">
      <label class="pick" class:is-drag={dragOn}
             ondragover={(event) => { event.preventDefault(); dragOn = true; }}
             ondragleave={() => (dragOn = false)}
             ondrop={onDrop}>
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/upload.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        <span>{uploading ? `داره بارگذاری می‌شه… (${faNum(uploading)})` : 'انتخاب تصویر یا کشیدن و رها کردن'}</span>
        <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple onchange={onPick}
               disabled={uploading > 0} />
      </label>
      <p class="hint">png، jpg، webp یا gif · هر فایل حداکثر {faNum(Math.round(maxBytes / (1024 * 1024)))} مگابایت</p>
    </div>

    <div class="orphan-bar dl-card">
      <div>
        <strong>پاک‌سازی فایل‌های بی‌استفاده</strong>
        <p class="hint">فایل‌های قدیمی‌تر از ۲۴ ساعت که هیچ مطلبی به آن‌ها لینک نیست (آپلودهای اضافه و پوشه‌های موقت). هر فایلی که جایی استفاده شده باشد دست نمی‌خورد.</p>
      </div>
      <div class="acts">
        <button class="btn secondary small" type="button" onclick={() => orphanSweep(true)} disabled={orphanBusy}>
          {orphanBusy ? 'داره بررسی می‌کنه…' : 'بررسی فایل‌های اضافه'}
        </button>
        {#if orphanPreview && orphanPreview.orphan_count > 0}
          <button class="btn small" type="button" onclick={() => orphanSweep(false)} disabled={orphanBusy}>
            حذف {faNum(orphanPreview.orphan_count)} فایل ({mbLabel(orphanPreview.orphan_bytes)})
          </button>
        {/if}
      </div>
      {#if orphanNotice}<p class="hint" role="status">{orphanNotice}</p>{/if}
    </div>

    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if notice}<p class="success" role="status">{notice}</p>{/if}

    <div class="list-head">
      <span class="list-count">{faNum(items.length)} تصویر در گالری</span>
      <button class="btn secondary small" type="button" onclick={load} disabled={loading}>به‌روزرسانی</button>
    </div>

    {#if loading && !items.length}
      <p class="row-sub">داره گالری رو می‌خونه…</p>
    {:else if items.length}
      <ul class="media-grid">
        {#each items as item (item.name)}
          <li class="media-card dl-card">
            <a class="thumb" href={item.url} target="_blank" rel="noopener noreferrer">
              <img src={item.url} alt={item.name} loading="lazy" decoding="async" />
            </a>
            <div class="meta">
              <span class="name" dir="ltr">{item.name}</span>
              <span class="stats dl-stats">
                <span class="dl-stat"><b>{item.size_label}</b></span>
                <i aria-hidden="true">·</i>
                <span class="dl-stat">{#if item.width}<b>{faNum(item.width)}×{faNum(item.height)}</b>{:else}—{/if}</span>
                <i aria-hidden="true">·</i>
                <span class="dl-stat">{stamp(item.created_at)}</span>
              </span>
            </div>
            <div class="acts">
              <button class="btn small" type="button" onclick={() => copyLink(item)}>
                {#if copiedName === item.name}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/check.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /> کپی شد{:else}<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /> کپی لینک{/if}
              </button>
              <button class="btn small secondary" type="button" onclick={() => remove(item)} disabled={busyName === item.name}>
                <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/trash.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" /> حذف
              </button>
            </div>
            <p class="url" dir="ltr">{item.url}</p>
          </li>
        {/each}
      </ul>
    {:else}
      <div class="empty-state">
        <p>گالری خالیه؛ اولین تصویر رو از دکمهٔ بالا بارگذاری کن.</p>
      </div>
    {/if}
  {/if}

</div>


<style>
  .upload-bar{margin-bottom:var(--s3)}
  .orphan-bar{margin-bottom:var(--s3);display:grid;gap:10px}
  .orphan-bar .hint{margin:4px 0 0}
  .orphan-bar .acts{display:flex;gap:8px;flex-wrap:wrap}
  .pick{
    display:flex;align-items:center;justify-content:center;gap:10px;
    min-height:96px;padding:14px;text-align:center;cursor:pointer;
    border:0;border-radius:0;background:var(--surface-2);
    font-size:var(--fs-meta);color:var(--w-72);
  }
  .pick:hover,.pick.is-drag{color:var(--ink);background:var(--surface-3)}
  .pick input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
  .hint{margin:8px 0 0;font-size:var(--fs-cap);color:var(--w-56)}
  .media-grid{list-style:none;margin:0;padding:0;display:grid;gap:var(--s3);grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}
  .media-card{display:grid;gap:10px;align-content:start;min-width:0}
  .thumb{display:block;aspect-ratio:16/10;overflow:hidden;border:0;border-radius:0;background:var(--paper)}
  .thumb img{width:100%;height:100%;object-fit:cover;display:block}
  .meta{display:grid;gap:3px;min-width:0}
  .name{font-size:var(--fs-cap);color:var(--w-72);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .stats{font-size:var(--fs-cap)}
  .acts{display:flex;gap:8px;flex-wrap:wrap}
  .acts .btn{flex:1 1 auto;display:inline-flex;align-items:center;justify-content:center;gap:6px}
  .url{margin:0;font-size:var(--fs-cap);color:var(--w-38);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  @media (hover:none) and (pointer:coarse){
    .media-grid{grid-template-columns:1fr 1fr;gap:10px}
    .median-card,.media-card{padding:10px}
    .pick{min-height:110px;border-radius:0}
    .acts .btn{min-height:38px;border-radius:0}
    .url{display:none}
  }
  @media(max-width:380px){.media-grid{grid-template-columns:1fr}}
</style>
