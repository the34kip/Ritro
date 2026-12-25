<script lang="ts">
  /** /admin/support — the staff inbox for /support tickets: list, read, reply and change status. */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';
  import { faDate } from '$lib/dates';

  type Ticket = {
    id: number; subject: string; topic: string; status: string; user_id: number | null;
    user_email: string; user_name: string; created_at: string | null; updated_at: string | null;
    messages?: { id: number; author: string; author_role: string; is_staff: boolean; body: string; created_at: string }[];
  };
  const STATUS_LABELS: Record<string, string> = { open: 'باز', reviewing: 'در حال بررسی', resolved: 'حل شده', closed: 'بسته' };
  const TOPIC_LABELS: Record<string, string> = { general: 'عمومی', account: 'حساب', download: 'دانلود', copyright: 'حذف محتوا', security: 'امنیت', suggestion: 'پیشنهاد', advertising: 'تبلیغات' };

  let rows = $state<Ticket[]>([]);
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busy = $state(false);
  let openId = $state<number | null>(null);
  let current = $state<Ticket | null>(null);
  let replyBody = $state('');
  let statusFilter = $state('all');

  const filtered = $derived(statusFilter === 'all' ? rows : rows.filter((row) => row.status === statusFilter));

  async function load() {
    loading = true; error = '';
    try {
      const payload = await api<{ items: Ticket[] }>('/api/support/tickets');
      rows = payload.items ?? [];
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست تیکت ها نیامد؛ یه بار دیگه بزن';
    } finally { loading = false; }
  }

  async function openTicket(id: number) {
    if (openId === id) { openId = null; current = null; return; }
    openId = id; current = null; replyBody = ''; error = '';
    try {
      const payload = await api<{ ticket: Ticket }>(`/api/support/tickets/${id}`);
      current = payload.ticket;
    } catch (cause) { error = cause instanceof Error ? cause.message : 'تیکت نیامد'; }
  }

  async function reply() {
    if (!current || busy || !replyBody.trim()) return;
    busy = true; error = ''; notice = '';
    try {
      const payload = await api<{ ticket: Ticket }>(`/api/support/tickets/${current.id}/messages`, {
        method: 'POST', body: JSON.stringify({ body: replyBody.trim() })
      });
      current = payload.ticket; replyBody = '';
      notice = 'پاسخ ثبت شد.';
      await load();
    } catch (cause) { error = cause instanceof Error ? cause.message : 'پاسخ ثبت نشد'; }
    finally { busy = false; }
  }

  async function setStatus(status: string) {
    if (!current || busy) return;
    busy = true; error = ''; notice = '';
    try {
      const payload = await api<{ ticket: Ticket }>(`/api/support/tickets/${current.id}/status`, {
        method: 'PATCH', body: JSON.stringify({ status })
      });
      current = payload.ticket;
      notice = 'وضعیت تیکت عوض شد.';
      await load();
    } catch (cause) { error = cause instanceof Error ? cause.message : 'وضعیت عوض نشد'; }
    finally { busy = false; }
  }

  onMount(() => { loadPanel(); load(); });
</script>

<div class="admin-panel">

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}
  <div class="list-head">
    <span class="list-count">{fa(filtered.length)} تیکت</span>
    <div class="filters">
      {#each [['all', 'همه'], ['open', 'باز'], ['reviewing', 'در حال بررسی'], ['resolved', 'حل شده'], ['closed', 'بسته']] as [value, label] (value)}
        <button class="chip" class:active={statusFilter === value} type="button" onclick={() => (statusFilter = value)}>{label}</button>
      {/each}
    </div>
  </div>
  {#if loading && !rows.length}
    <div class="empty-state">داره میاد…</div>
  {:else if !filtered.length}
    <div class="empty-state">تیکتی با این وضعیت نیست.</div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead><tr><th>موضوع</th><th>کاربر</th><th>نوع</th><th>وضعیت</th><th>آخرین به روزرسانی</th><th></th></tr></thead>
        <tbody>
          {#each filtered as row (row.id)}
            <tr>
              <td data-label="موضوع"><strong>{row.subject}</strong><div class="row-sub">#{fa(row.id)}</div></td>
              <td data-label="کاربر" class="row-sub">{row.user_name || '—'}<div dir="ltr">{row.user_email || ''}</div></td>
              <td data-label="نوع">{TOPIC_LABELS[row.topic] || row.topic}</td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.status === 'open' || row.status === 'resolved'}>{STATUS_LABELS[row.status] || row.status}</span></td>
              <td data-label="آخرین به روزرسانی" class="row-sub">{row.updated_at ? faDate(row.updated_at) : '—'}</td>
              <td><button class="btn secondary small" type="button" onclick={() => openTicket(row.id)}>{openId === row.id ? 'بستن' : 'باز کردن'}</button></td>
            </tr>
            {#if openId === row.id}
              <tr class="detail"><td colspan="6">
                {#if !current}
                  <p class="row-sub">داره میاد…</p>
                {:else}
                  <div class="ticket-detail">
                    <div class="ticket-msgs">
                      {#each current.messages ?? [] as message (message.id)}
                        <div class="ticket-msg" class:staff={message.is_staff}>
                          <div class="row-sub"><strong><bdi dir="auto">{message.author}</bdi></strong> · {message.is_staff ? 'پشتیبانی' : 'کاربر'} · {faDate(message.created_at)}</div>
                          <p>{message.body}</p>
                        </div>
                      {/each}
                    </div>
                    <div class="field">
                      <label for={`reply-${row.id}`}>پاسخ</label>
                      <textarea id={`reply-${row.id}`} rows="3" bind:value={replyBody} maxlength="5000" placeholder="پاسخ به کاربر…"></textarea>
                    </div>
                    <div class="row-actions">
                      <button class="btn small" type="button" onclick={reply} disabled={busy || !replyBody.trim()}>ارسال پاسخ</button>
                      {#each [['open', 'باز'], ['reviewing', 'در حال بررسی'], ['resolved', 'حل شده'], ['closed', 'بسته']] as [value, label] (value)}
                        <button class="btn secondary small" type="button" onclick={() => setStatus(value)} disabled={busy || current.status === value}>{label}</button>
                      {/each}
                    </div>
                  </div>
                {/if}
              </td></tr>
            {/if}
          {/each}
        </tbody>
      </table>
    </div>
  {/if}

</div>


<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .ticket-detail{display:grid;gap:var(--s3);max-width:820px}
  .ticket-msgs{display:grid;gap:var(--s2)}
  .ticket-msg{border:0;border-radius:0;padding:var(--s2);background:var(--surface-2)}
  .ticket-msg p{margin:6px 0 0;white-space:pre-line;font-size:var(--fs-meta);line-height:var(--lh-body)}
  .row-actions{display:flex;gap:6px;flex-wrap:wrap}
  .field textarea{width:100%;color:var(--ink);padding:10px;font:inherit}
</style>
