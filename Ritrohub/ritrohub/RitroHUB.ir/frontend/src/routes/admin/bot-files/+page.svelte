<script lang="ts">
  /**
   * /admin/bot-files — the ریت bot's file table (release 74).
   *
   * One row per فارسی‌ساز file the bot hands out inside Telegram: the game name and its
   * aliases (a group question «کسی فارسی‌ساز X رو داره؟» is matched against them), the
   * Telegram document file_id (the bot sends the file by this id — nothing is uploaded or
   * stored), an optional caption and the link back to the chat or post the file came from.
   * The bot reads this table first and falls back to site/archive links when no row matches.
   */
  import { onMount } from 'svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { api } from '$lib/api';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type BotFileRow = {
    id: number; game: string; title: string; aliases: string[];
    file_id: string; caption: string; source_url: string; enabled: boolean;
    added_at: string | null; updated_at: string | null;
  };

  let rows = $state<BotFileRow[]>([]);
  let loading = $state(true);
  let busy = $state(false);
  let error = $state('');
  let notice = $state('');
  let newGame = $state(''); let newTitle = $state(''); let newAliases = $state('');
  let newFileId = $state(''); let newCaption = $state(''); let newSource = $state('');

  const aliasText = (row: BotFileRow) => (row.aliases ?? []).join('، ');
  const splitAliases = (value: string) =>
    value.split(/[،,\n]/).map((item) => item.trim()).filter(Boolean).slice(0, 20);

  async function load() {
    loading = true; error = '';
    try {
      const payload = await api<{ items: BotFileRow[] }>('/api/admin/bot-files');
      rows = payload.items ?? [];
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست فایل‌های ربات نیامد؛ یه بار دیگه بزن';
    } finally { loading = false; }
  }

  onMount(() => { loadPanel(); load(); });

  async function create() {
    if (busy || !newGame.trim() || !newFileId.trim()) return;
    busy = true; error = ''; notice = '';
    try {
      await api('/api/admin/bot-files', {
        method: 'POST',
        body: JSON.stringify({
          game: newGame.trim(), title: newTitle.trim(), aliases: splitAliases(newAliases),
          file_id: newFileId.trim(), caption: newCaption.trim(), source_url: newSource.trim(), enabled: true
        })
      });
      notice = `«${newGame.trim()}» ثبت شد.`;
      newGame = ''; newTitle = ''; newAliases = ''; newFileId = ''; newCaption = ''; newSource = '';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ثبت نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }

  async function save(row: BotFileRow, aliasesRaw?: string) {
    if (busy) return;
    busy = true; error = ''; notice = '';
    try {
      await api(`/api/admin/bot-files/${row.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          game: row.game, title: row.title,
          aliases: aliasesRaw === undefined ? row.aliases : splitAliases(aliasesRaw),
          file_id: row.file_id, caption: row.caption, source_url: row.source_url,
          enabled: Boolean(row.enabled)
        })
      });
      notice = `«${row.game}» ذخیره شد.`;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }

  async function toggle(row: BotFileRow) {
    row.enabled = !row.enabled;
    await save(row);
  }

  async function remove(row: BotFileRow) {
    if (busy) return;
    if (!confirm(`«${row.game}» از فهرست ربات حذف بشه؟`)) return;
    busy = true; error = ''; notice = '';
    try {
      await api(`/api/admin/bot-files/${row.id}`, { method: 'DELETE' });
      notice = `«${row.game}» حذف شد.`;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }
</script>

<Seo title="فایل‌های ربات | ریتروهاب" description="فارسی‌سازهایی که ربات ریت با file_id تلگرام در گروه‌ها می‌فرستد."
     path="/admin/bot-files" robots={ROBOTS_PRIVATE} />

<AdminShell section="bot-files" title="فایل‌های ربات"
  description="هر فارسی‌سازی که ربات ریت در گروه‌ها می‌فرسته این‌جا نگهداری می‌شه: اسم بازی و نام‌های دیگرش، file_id فایل تلگرام و کپشن. ربات اول از همین جدول می‌فرسته و اگه ردیفی نبود، لینک سایت و آرشیو رو می‌ده.">
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  <section class="simple-card add-card">
    <h2>فارسی‌ساز تازه</h2>
    <p class="hint">file_id رو از خود تلگرام بردار: پیام فایل رو برای ربات فوروارد کن یا از لاگ ربات بخون؛ ربات همون file_id رو در هر گروه و چت خصوصی می‌فرسته و چیزی روی سرور ذخیره نمی‌شه.</p>
    <div class="form-grid">
      <div class="field"><label for="bf-game">اسم بازی</label><input id="bf-game" bind:value={newGame} maxlength="120" placeholder="مثلاً Deadlock" /></div>
      <div class="field"><label for="bf-title">عنوان (اختیاری)</label><input id="bf-title" bind:value={newTitle} maxlength="160" placeholder="فارسی‌ساز Deadlock" /></div>
      <div class="field"><label for="bf-aliases">نام‌های دیگر (با ویرگول)</label><input id="bf-aliases" bind:value={newAliases} maxlength="600" placeholder="دلاک‌لاک، deadlock persian" /></div>
      <div class="field"><label for="bf-file">file_id تلگرام</label><input id="bf-file" dir="ltr" bind:value={newFileId} maxlength="512" placeholder="BQACAgQAAx…" /></div>
      <div class="field"><label for="bf-caption">کپشن فایل (اختیاری)</label><input id="bf-caption" bind:value={newCaption} maxlength="1000" placeholder="فارسی‌ساز Deadlock — نسخهٔ آخر" /></div>
      <div class="field"><label for="bf-source">لینک منبع (اختیاری)</label><input id="bf-source" dir="ltr" bind:value={newSource} maxlength="1024" placeholder="https://t.me/Ritro_peak/…" /></div>
    </div>
    <button class="btn small" type="button" onclick={create} disabled={busy || !newGame.trim() || !newFileId.trim()}>
      {busy ? 'داره ثبت می‌کنه…' : 'ثبت در فهرست ربات'}
    </button>
  </section>

  <div class="list-head">
    <span class="list-count">{fa(rows.length)} فایل</span>
  </div>

  {#if loading && !rows.length}
    <div class="empty-state">داره میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      <p>هنوز فایلی برای ربات ثبت نشده.</p>
      <p class="hint">ربات تا وقتی ردیفی نباشه فقط لینک سایت و آرشیو رو می‌فرسته.</p>
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense bot-file-table">
        <thead><tr><th>بازی و عنوان</th><th>نام‌های دیگر</th><th>file_id و کپشن</th><th>وضعیت</th><th></th></tr></thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr>
              <td data-label="بازی و عنوان" class="stack">
                <input class="cell-input" bind:value={row.game} maxlength="120" aria-label="اسم بازی" />
                <input class="cell-input" bind:value={row.title} maxlength="160" placeholder="عنوان" aria-label="عنوان" />
                <input class="cell-input" dir="ltr" bind:value={row.source_url} maxlength="1024" placeholder="لینک منبع" aria-label="لینک منبع" />
              </td>
              <td data-label="نام‌های دیگر">
                <input class="cell-input" value={aliasText(row)} maxlength="600" aria-label="نام‌های دیگر"
                       oninput={(event) => (row.aliases = splitAliases(event.currentTarget.value))} />
              </td>
              <td data-label="file_id و کپشن" class="stack">
                <input class="cell-input" dir="ltr" bind:value={row.file_id} maxlength="512" aria-label="file_id تلگرام" />
                <input class="cell-input" bind:value={row.caption} maxlength="1000" placeholder="کپشن" aria-label="کپشن" />
              </td>
              <td data-label="وضعیت">
                <button class="state-pill" class:on={row.enabled} type="button" onclick={() => toggle(row)} disabled={busy}
                        aria-pressed={row.enabled}>
                  {row.enabled ? 'فعال' : 'خاموش'}
                </button>
              </td>
              <td data-label="کارها">
                <div class="row-actions">
                  <button class="btn small" type="button" onclick={() => save(row)} disabled={busy}>ذخیره</button>
                  <button class="btn secondary small" type="button" onclick={() => remove(row)} disabled={busy}>حذف</button>
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</AdminShell>

<style>
  .add-card{margin-bottom:var(--s4)}
  .form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:var(--s2);margin-bottom:var(--s3)}
  .cell-input{width:100%;min-width:120px;color:var(--ink);padding:8px 10px;font:inherit;font-size:var(--fs-cap)}
  .cell-input:focus{outline:none}
  .stack{display:grid;gap:4px}
  .row-actions{display:flex;gap:6px;flex-wrap:wrap}
  .state-pill{border:0;cursor:pointer}
  @media (hover:none) and (pointer:coarse){.bot-file-table td{min-width:0}.cell-input{font-size:var(--fs-body)}}
</style>
