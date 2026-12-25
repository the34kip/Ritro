<script lang="ts">
  /**
   * /admin/groups — approve or reject upload groups (release 79).
   *
   * A group is registered by a signed-in account in /upload; until an admin or the owner
   * approves it, its members may not upload anything. Each card shows the group's name,
   * description, link, creator and members, plus a note box and the two decisions.
   */
  import { onMount } from 'svelte';
  import { api, ApiError } from '$lib/api';
  import { faDate } from '$lib/dates';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Group = {
    id: number; name: string; description: string; link: string; status: string;
    status_label: string; moderation_note: string; created_by: string; created_at: string;
    reviewed_at: string; members: { user_id: number; username: string; display_name: string; role: string }[];
  };
  const TABS = [
    { value: 'pending', label: 'در انتظار' },
    { value: 'approved', label: 'تأییدشده' },
    { value: 'rejected', label: 'ردشده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Group[]>([]);
  let counts = $state<Record<string, number>>({});
  let filter = $state('pending');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let notes = $state<Record<number, string>>({});
  let busyId = $state<number | null>(null);

  onMount(() => {
    loadPanel();
    load('pending');
  });

  async function load(next = filter) {
    loading = true; error = '';
    try {
      const result = await api<{ items: Group[]; counts: Record<string, number> }>(
        `/api/admin/groups?status=${encodeURIComponent(next)}`);
      rows = result.items ?? [];
      counts = result.counts ?? {};
      filter = next;
      notes = Object.fromEntries(rows.map((row) => [row.id, row.moderation_note ?? '']));
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست گروه ها نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function moderate(group: Group, action: 'approve' | 'reject') {
    if (busyId) return;
    const note = (notes[group.id] ?? '').trim();
    if (action === 'reject' && !note) { error = 'برای رد کردن، دلیلش رو تو یادداشت بنویس'; return; }
    busyId = group.id; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/admin/groups/${group.id}/moderate`, {
        method: 'POST', body: JSON.stringify({ action, note })
      });
      notice = result.message || (action === 'approve' ? 'گروه تأیید شد.' : 'گروه رد شد.');
      await load(filter);
      loadPanel(true);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'انجام نشد؛ یه بار دیگه بزن';
      error = cause instanceof ApiError && cause.field ? `${message}` : message;
    } finally {
      busyId = null;
    }
  }
</script>

<div class="admin-panel">

  <div class="list-head">
    <div class="filters">
      {#each TABS as tab (tab.value)}
        <button class="chip" class:active={filter === tab.value} type="button" onclick={() => load(tab.value)}>
          {tab.label}{#if tab.value !== 'all'}<small>{fa(counts[tab.value] || 0)}</small>{/if}
        </button>
      {/each}
    </div>
  </div>
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if loading && !rows.length}
    <div class="empty-state">داره میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">گروهی با این وضعیت نیست.</div>
  {:else}
    <div class="group-list">
      {#each rows as group (group.id)}
        <article class="group-card">
          <header class="group-head">
            <h2>{group.name}</h2>
            <span class="state-pill" class:on={group.status === 'approved'}>{group.status_label}</span>
          </header>
          {#if group.description}<p class="group-desc">{group.description}</p>{/if}
          {#if group.link}
            <p class="row-sub">لینک: <a href={group.link} target="_blank" rel="noopener noreferrer" dir="ltr">{group.link}</a></p>
          {/if}
          <p class="row-sub">
            ثبت کننده: {group.created_by || '—'}{#if group.created_at} · {faDate(group.created_at)}{/if}
            {#if group.reviewed_at} · بررسی: {faDate(group.reviewed_at)}{/if}
          </p>
          <p class="row-sub">
            عضوها ({fa(group.members?.length || 0)}):
            {#if group.members?.length}
              {group.members.map((m) => `${m.display_name || m.username}${m.role === 'leader' ? ' (سرگروه)' : ''}`).join('، ')}
            {:else}—{/if}
          </p>
          {#if group.moderation_note}
            <p class="row-sub">یادداشت قبلی: {group.moderation_note}</p>
          {/if}
          {#if group.status === 'pending' || group.status === 'rejected'}
            <div class="field">
              <label for={`group-note-${group.id}`}>یادداشت بررسی</label>
              <input id={`group-note-${group.id}`} bind:value={notes[group.id]} maxlength="500"
                     placeholder="برای رد کردن بنویس چرا؛ برای تأیید خالی هم می شود" />
            </div>
            <div class="row-actions">
              <button class="btn small" type="button" onclick={() => moderate(group, 'approve')} disabled={busyId === group.id}>تأیید گروه</button>
              <button class="btn secondary small" type="button" onclick={() => moderate(group, 'reject')} disabled={busyId === group.id}>رد با یادداشت</button>
            </div>
          {/if}
        </article>
      {/each}
    </div>
  {/if}

</div>


<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap;margin-bottom:var(--s3)}
  .group-list{display:grid;gap:var(--s3)}
  .group-card{border:0;padding:var(--s3) var(--s4);display:grid;gap:6px}
  .group-head{display:flex;justify-content:space-between;align-items:center;gap:var(--s2);flex-wrap:wrap}
  .group-head h2{margin:0;font-size:var(--fs-h3);font-family:var(--face-display)}
  .group-desc{margin:0;font-size:var(--fs-meta);line-height:1.8;color:var(--w-72)}
  .row-sub{margin:0;font-size:var(--fs-cap);color:var(--w-56);line-height:1.8;overflow-wrap:anywhere}
  .field{display:grid;gap:4px;margin-top:6px}
  .field label{font-size:var(--fs-cap);color:var(--w-72)}
  .state-pill{font-size:var(--fs-cap);border:0;padding:1px 8px;border-radius:0}
  .state-pill.on{color:var(--accent,var(--ink))}
</style>
