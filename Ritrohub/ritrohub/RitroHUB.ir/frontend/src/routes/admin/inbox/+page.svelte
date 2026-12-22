<script lang="ts">
  /**
   * /admin/inbox — the one staff inbox (release 104). Three tabs: broken-link reports,
   * feedback and support tickets. The old /admin/reports, /admin/feedback and
   * /admin/support addresses redirect here with the tab already picked.
   */
  import { page } from '$app/state';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import ReportsPanel from '$lib/components/admin/ReportsPanel.svelte';
  import FeedbackPanel from '$lib/components/admin/FeedbackPanel.svelte';
  import SupportPanel from '$lib/components/admin/SupportPanel.svelte';

  let tab = $derived.by(() => {
    const value = page.url.searchParams.get('tab') ?? 'reports';
    return ['reports', 'feedback', 'support'].includes(value) ? value : 'reports';
  });
</script>

<AdminShell section="inbox" title="صندوق پیام‌ها" description="گزارش لینک خراب، بازخورد و تیکت‌های پشتیبانی در یک صفحه؛ با تب بالا جابه‌جا شو.">
  <nav class="admin-tabs" aria-label="بخش‌های صندوق پیام‌ها">
    <a class="chip" class:active={tab === 'reports'} href="/admin/inbox?tab=reports">گزارش لینک خراب</a>
    <a class="chip" class:active={tab === 'feedback'} href="/admin/inbox?tab=feedback">بازخورد</a>
    <a class="chip" class:active={tab === 'support'} href="/admin/inbox?tab=support">پشتیبانی</a>
  </nav>
  {#if tab === 'feedback'}
    <FeedbackPanel />
  {:else if tab === 'support'}
    <SupportPanel />
  {:else}
    <ReportsPanel />
  {/if}
</AdminShell>
