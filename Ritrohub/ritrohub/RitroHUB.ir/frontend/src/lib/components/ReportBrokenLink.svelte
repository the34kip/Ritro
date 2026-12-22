<script lang="ts">
  /**
   * «گزارش لینک خراب»: a small inline form, used once per download part and once for the
   * whole item. It posts to /api/downloads/{slug}/report and disappears once accepted;
   * reports are only visible to staff.
   */
    import { api } from '$lib/api';

  let {
    slug,
    partIndex = null,
    partLabel = ''
  }: { slug: string; partIndex?: number | null; partLabel?: string } = $props();

  const reasons = [
    { value: 'link_dead', label: 'لینک باز نمی‌شه' },
    { value: 'file_corrupt', label: 'فایل خرابه' },
    { value: 'password_wrong', label: 'رمز فایل درست نیست' },
    { value: 'wrong_content', label: 'با توضیحات نمی‌خونه' },
    { value: 'other', label: 'یه چیز دیگه' }
  ];

  let open = $state(false);
  let reason = $state('link_dead');
  let note = $state('');
  let busy = $state(false);
  let message = $state('');
  let failed = $state('');

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    busy = true;
    failed = '';
    message = '';
    try {
      const result = await api<{ ok: boolean; message: string; duplicate: boolean }>(
        `/api/downloads/${encodeURIComponent(slug)}/report`,
        { method: 'POST', body: JSON.stringify({ part_index: partIndex, reason, note }) }
      );
      message = result.message || 'گزارشت ثبت شد';
      open = false;
      note = '';
    } catch (cause) {
      failed = cause instanceof Error ? cause.message : 'گزارشت ثبت نشد؛ یه بار دیگه بزن';
    } finally {
      busy = false;
    }
  }
</script>

<span class="report">
  <button class="report-toggle" type="button" aria-expanded={open} onclick={() => (open = !open)}>
    <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/flag.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />{partLabel ? `گزارش لینک خراب ${partLabel}` : 'گزارش لینک خراب'}
  </button>
  {#if open}
    <form class="report-form" onsubmit={submit}>
      <label class="sr-label" for={`reason-${slug}-${partIndex ?? 'all'}`}>چرا خرابه</label>
      <select id={`reason-${slug}-${partIndex ?? 'all'}`} bind:value={reason}>
        {#each reasons as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
      </select>
      <label class="sr-label" for={`note-${slug}-${partIndex ?? 'all'}`}>توضیح (اختیاری)</label>
      <input id={`note-${slug}-${partIndex ?? 'all'}`} bind:value={note} maxlength="500"
             placeholder="مثلاً ۴۰۴ می‌ده یا فایل نصفه‌ست" />
      <button class="send" type="submit" disabled={busy}>{busy ? 'داره می‌ره…' : 'بفرست'}</button>
    </form>
  {/if}
  {#if message}<span class="report-note ok" role="status">{message}</span>{/if}
  {#if failed}<span class="report-note bad" role="alert">{failed}</span>{/if}
</span>

<style>
  .report{display: inline-flex;flex-wrap: wrap;align-items: center;gap: 8px;font-size:var(--fs-cap)}
  .report-toggle{display: inline-flex;align-items: center;gap: 5px;background: none;border:0;padding: 0;color: var(--w-38);font-size:var(--fs-cap);cursor: pointer}
  .report-toggle:hover{color: var(--w-80)}
  .report-form{display: flex;flex-wrap: wrap;gap: 6px;align-items: center;margin-top: 6px;width: 100%}
  .report-form select,.report-form input{padding: 7px 9px;color: var(--ink);font-size:var(--fs-cap);min-width: 0}
  .report-form input{flex: 1;min-width: 180px}
  .report-form .send{border:0;background: var(--surface-2);color: var(--ink);border-radius:0;padding: 7px 11px;font-size:var(--fs-cap)}
  .report-form .send:disabled{opacity: .6}
  .report-note{font-size:var(--fs-cap)}
  .report-note.ok{color: var(--ink)}
  .report-note.bad{color: var(--ink)}
  .sr-label{position: absolute;width: 1px;height: 1px;overflow: hidden;clip: rect(0 0 0 0);white-space: nowrap}
  @media (hover:none) and (pointer:coarse){
    .report-form{gap:8px}
    .report-form select,.report-form .send{min-height:40px}
    .report-form input{min-width:0;flex:1 1 100%;min-height:40px}
    .report-toggle{min-height:36px}
  }
</style>
