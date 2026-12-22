<script lang="ts">
  /**
   * /admin/owner — the owner's own space, apart from the daily content work.
   *
   * Four things live here and nowhere else: who is on staff and with which role, the audit
   * trail of everything the panel has done, the configured owner identity the server proves,
   * and a plain list of where the handful of heavy actions are (a role, a listing taken down,
   * a source removed, the site's own words) — each with one line about what it costs.
   *
   * The server answers /api/admin/owner/summary to the owner account only, so an admin or a
   * content admin gets a 403 here no matter what the panel draws.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { SITE_TIME_ZONE, faDate } from '$lib/dates';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import Switch from '$lib/components/Switch.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Owner = {
    provider: string; github_username: string; github_id: string | null;
    account_id: number | null; account_username: string | null; authenticated: boolean;
  };
  type Staff = {
    id: number; username: string; display_name: string; email: string | null; role: string;
    role_label: string; is_active: boolean; email_verified: boolean;
    last_login_at: string | null; created_at: string;
  };
  type AuditRow = { id: number; at: string; action: string; detail: string; ip: string; actor: string; actor_id: number | null };
  type AuditPager = { page: number; per_page: number; total: number; pages: number };
  type Summary = { owner: Owner; staff: Staff[]; audit: AuditRow[]; counts: Record<string, number>; audit_pagination?: AuditPager };
  type CapabilityRow = {
    key: string; label: string; description: string; owner: boolean; locked: boolean;
    roles: Record<string, boolean>; role_sources?: Record<string, string>;
  };
  type CapabilityUser = {
    id: number; username: string; display_name: string; role: string; role_label: string;
    overrides: Record<string, boolean>; effective: Record<string, boolean>;
  };
  type CapabilityMatrix = {
    capabilities: CapabilityRow[];
    roles: { key: string; label: string }[];
    users: CapabilityUser[];
  };

  let summary = $state<Summary | null>(null);
  let auditPage = $state(1);
  let capabilityMatrix = $state<CapabilityMatrix | null>(null);
  let capUserId = $state<number | null>(null);
  let capBusy = $state('');
  let capNotice = $state('');
  let capError = $state('');
  const capUser = $derived(capabilityMatrix?.users.find((user) => user.id === capUserId) ?? null);
  let loading = $state(true);
  let error = $state('');
  let openAudit = $state<number | null>(null);
  type OutboxRow = {
    id: number; listing_id: number; kind: string; ref_id: number | null; payload: string;
    status: string; attempts: number; last_error: string;
    next_attempt_at: string | null; sent_at: string | null; created_at: string | null;
  };
  type TelegramSettings = {
    enabled: boolean; has_token: boolean; channel: string; proxy: string; template: string;
    outbox: OutboxRow[];
  };
  let telegram = $state<TelegramSettings | null>(null);
  let tgEnabled = $state(false);
  let tgChannel = $state('');
  let tgToken = $state('');
  let tgProxy = $state('');
  let tgTemplate = $state('');
  let tgBusy = $state(false);
  let tgMessage = $state('');
  let tgError = $state('');
  let tgTest = $state<{ ok: boolean; text: string } | null>(null);

  type ComposeButton = { text: string; kind: 'url' | 'callback' | 'copy'; value: string; row: string };
  type ComposeRecent = {
    at: string; channel: string; text: string; image_url: string; buttons: any[];
    ok: boolean; error: string; message_id: number | null;
  };
  type BotSyncState = {
    url: string; has_key: boolean; key_prefix: string;
    last: Record<string, any>;
  };
  let composeChannel = $state('@Ritro_peak');
  let composeText = $state('');
  let composeImage = $state('');
  let composeButtons = $state<ComposeButton[]>([
    { text: 'باز کردن در ریترو', kind: 'url', value: 'https://ritrohub.ir', row: '' }
  ]);
  let composeBusy = $state(false);
  let composeMessage = $state('');
  let composeError = $state('');
  let composeRecent = $state<ComposeRecent[]>([]);
  let botSyncState = $state<BotSyncState | null>(null);
  let botSyncKey = $state('');
  let botSyncBusy = $state(false);
  let botSyncError = $state('');
  let botSyncMessage = $state('');
  const BTN_KIND_LABELS: Record<string, string> = { url: 'لینک', callback: 'کالبک', copy: 'کپی متن' };
  const composePreviewRows = $derived.by(() => {
    const rows: ComposeButton[][] = [];
    const byKey = new Map<string, ComposeButton[]>();
    composeButtons.forEach((button, index) => {
      const key = button.row.trim() === '' ? `solo-${index}` : `row-${button.row.trim()}`;
      let row = byKey.get(key);
      if (!row) { row = []; byKey.set(key, row); rows.push(row); }
      if (button.text.trim()) row.push(button);
    });
    return rows.filter((row) => row.length);
  });

  type RitBotStatus = {
    alive: boolean; running: boolean; enabled: boolean; token_configured: boolean; token_source: string;
    bot_username: string; webhook_cleared: boolean; last_ok_iso: string; last_poll_iso: string;
    last_error: string; last_error_iso: string; polls_ok: number; updates: number; replies: number;
    files_sent: number; panel_has_token: boolean; panel_proxy_set: boolean;
    library_files?: number; library_chat?: string;
  };
  let botStatus = $state<RitBotStatus | null>(null);
  let botBusy = $state(false);
  let botMessage = $state('');

  async function loadBotStatus() {
    try {
      botStatus = await api<RitBotStatus>('/api/admin/owner/telegram/rit-bot');
    } catch {
      botStatus = null;
    }
  }

  async function restartBot() {
    if (botBusy) return;
    botBusy = true; botMessage = '';
    try {
      const result = await api<{ restarted: boolean; pending?: boolean; status?: RitBotStatus }>(
        '/api/admin/owner/telegram/rit-bot/restart', { method: 'POST', body: JSON.stringify({}) });
      if (result.status) botStatus = result.status;
      botMessage = result.restarted
        ? (result.pending ? 'درخواست ری‌استارت ثبت شد؛ پولر بعد از پاسخ تلگرام از نو وصل می‌شه' : 'پولر ربات روشن شد')
        : 'ربات روشن نشد؛ اول توکن رو ذخیره کن';
    } catch (cause) {
      botMessage = cause instanceof Error ? cause.message : 'ری‌استارت انجام نشد';
    } finally {
      botBusy = false;
    }
  }


  const ACTION_LABELS: Record<string, string> = {
    'download.published': 'انتشار مطلب',
    'download.drafted': 'ثبت مطلب',
    'download.approve': 'تأیید مطلب',
    'download.reject': 'رد مطلب',
    'download.unpublish': 'برداشتن مطلب',
    'download.updated': 'ویرایش مطلب',
    'tag.approved': 'تأیید برچسب',
    'tag.unapproved': 'برداشتن تأیید برچسب',
    'tag.updated': 'تغییر برچسب',
    'tag.merged': 'ادغام برچسب',
    'registry.reordered': 'جابه‌جایی منابع',
    'owner.admin_grant': 'دادن نقش مدیر',
    'owner.admin_revoke': 'گرفتن نقش مدیر',
    'owner.role_change': 'تغییر نقش',
    'owner.trusted_grant': 'کاربر ویژه شد',
    'owner.trusted_revoke': 'کاربر ویژه برداشته شد',
    'admin.user_enable': 'فعال کردن حساب',
    'admin.user_disable': 'غیرفعال کردن حساب',
    'admin.session_revoke': 'بستن نشست',
    'admin.sessions_revoke_all': 'بستن همهٔ نشست‌ها',
    'owner.admin_allowlist_add': 'افزودن ایمیل مدیر',
    'owner.admin_allowlist_remove': 'برداشتن ایمیل مدیر',
    'admin.capability_changed': 'تغییر قابلیت ادمین'
  };
  /** A date and a clock time, in the site's own zone (the audit log needs the hour). */
  const faWhen = (value: string) =>
    new Date(value).toLocaleString('fa-IR', { timeZone: SITE_TIME_ZONE, dateStyle: 'short', timeStyle: 'short' });
  const actionLabel = (action: string) =>
    ACTION_LABELS[action] ?? action.replace(/^download\./, 'مطلب · ').replace(/\./g, ' · ');

  async function loadSummary(nextAuditPage = auditPage) {
    const data = await api<Summary>(`/api/admin/owner/summary?audit_page=${nextAuditPage}&audit_per_page=15`);
    summary = data;
    auditPage = data.audit_pagination?.page ?? nextAuditPage;
  }

  function applyCapabilityMatrix(matrix: CapabilityMatrix) {
    capabilityMatrix = matrix;
    if (!capUserId || !matrix.users.some((user) => user.id === capUserId)) {
      capUserId = matrix.users[0]?.id ?? null;
    }
  }

  async function toggleCapability(scope: 'role' | 'user', capability: string,
                                  enabled: boolean, role?: string, userId?: number | null) {
    const key = `${scope}:${role || userId || ''}:${capability}`;
    if (capBusy) return;
    capBusy = key;
    capError = '';
    capNotice = '';
    try {
      const result = await api<CapabilityMatrix & { ok: boolean }>('/api/admin/owner/capabilities', {
        method: 'PATCH',
        body: JSON.stringify({
          scope, capability, enabled,
          role: scope === 'role' ? role : null,
          user_id: scope === 'user' ? userId : null
        })
      });
      applyCapabilityMatrix(result);
      capNotice = 'ذخیره شد';
      window.setTimeout(() => { if (capNotice === 'ذخیره شد') capNotice = ''; }, 2200);
    } catch (cause) {
      capError = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
      try { applyCapabilityMatrix(await api<CapabilityMatrix>('/api/admin/owner/capabilities')); } catch { /* keep the old table */ }
    } finally {
      capBusy = '';
    }
  }

  const dangerLinks = [
    { href: '/admin/users', title: 'نقش‌ها و حساب‌ها', text: 'دادن یا گرفتن نقش، غیرفعال کردن حساب و بستن نشست‌ها. هر کدوم همون لحظه اثر می‌کنه' },
    { href: '/admin/downloads?status=approved', title: 'مطلب‌های منتشرشده', text: 'برداشتن یک مطلب از دسترس عمومی؛ صفحه‌اش برای کاربرا ۴۰۴ می‌شه' },
    { href: '/admin/sources', title: 'منابع و کلاینت‌ها', text: 'حذف یک ردیف از فهرست؛ مطلب‌هایی که بهش وصل بودن با مقدار‌های خودشون می‌مونن' },
    { href: '/admin/identity', title: 'متن‌ها و تبلیغ‌های سایت', text: 'تغییر متن‌های سایت و جایگاه‌های تبلیغ؛ ذخیره با پیش‌نویس جداست و با انتشار زنده می‌شه' }
  ];

  function applyTelegram(data: TelegramSettings) {
    telegram = data;
    tgEnabled = data.enabled;
    tgChannel = data.channel;
    tgProxy = data.proxy;
    tgTemplate = data.template;
  }

  async function saveTelegram() {
    tgBusy = true; tgError = ''; tgMessage = '';
    try {
      const data = await api<TelegramSettings>('/api/admin/owner/telegram', {
        method: 'PATCH',
        body: JSON.stringify({
          enabled: tgEnabled, channel: tgChannel, token: tgToken,
          proxy: tgProxy, template: tgTemplate
        })
      });
      applyTelegram(data);
      // Re-read the saved config so the form always shows exactly what the server kept
      // (the token is never returned; its field stays empty with «ثبت شده»).
      try { applyTelegram(await api<TelegramSettings>('/api/admin/owner/telegram')); } catch { /* saved response already applied */ }
      tgToken = '';
      tgMessage = 'تنظیمات کانال ذخیره شد';
    } catch (cause) {
      tgError = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
    } finally { tgBusy = false; }
  }

  async function testTelegramConnection() {
    tgBusy = true; tgError = ''; tgMessage = ''; tgTest = null;
    try {
      const result = await api<any>('/api/admin/owner/telegram/test', { method: 'POST' });
      if (result.ok) {
        const parts = [`ربات: @${result.bot_username || '—'}`, `کانال: ${result.channel_title || '—'}`];
        tgTest = { ok: true, text: parts.join(' · ') };
      } else {
        tgTest = { ok: false, text: result.error || 'اتصال برقرار نشد' };
      }
    } catch (cause) {
      tgTest = { ok: false, text: cause instanceof Error ? cause.message : 'تست اتصال انجام نشد' };
    } finally { tgBusy = false; }
  }

  async function postTelegramTest() {
    tgBusy = true; tgError = ''; tgMessage = ''; tgTest = null;
    try {
      const result = await api<any>('/api/admin/owner/telegram/post-test', { method: 'POST' });
      if (result.ok) {
        tgMessage = `پست تست برای «${result.title || 'مطلب'}» به کانال رفت.`;
      } else {
        tgError = result.error || 'پست تست ارسال نشد';
      }
      applyTelegram(await api<TelegramSettings>('/api/admin/owner/telegram'));
      tgToken = '';
    } catch (cause) {
      tgError = cause instanceof Error ? cause.message : 'پست تست ارسال نشد';
    } finally { tgBusy = false; }
  }

  const outboxStatus = (status: string) =>
    status === 'sent' ? 'ارسال‌شده' : status === 'failed' ? 'ناموفق' : 'در نوبت';

  function addComposeButton() {
    composeButtons = [...composeButtons, { text: '', kind: 'url', value: '', row: '' }];
  }

  function removeComposeButton(index: number) {
    composeButtons = composeButtons.filter((_, i) => i !== index);
  }

  function updateComposeButton(index: number, patch: Partial<ComposeButton>) {
    composeButtons = composeButtons.map((button, i) => (i === index ? { ...button, ...patch } : button));
  }

  function setComposeKind(index: number, kind: string) {
    const clean: ComposeButton['kind'] = kind === 'callback' || kind === 'copy' ? kind : 'url';
    updateComposeButton(index, { kind: clean });
  }

  async function loadComposeMeta() {
    try {
      const data = await api<{ channel: string; recent: ComposeRecent[] }>('/api/admin/owner/telegram/custom-posts');
      composeChannel = data.channel || '@Ritro_peak';
      composeRecent = data.recent || [];
    } catch { /* the panel still works without the history */ }
  }

  async function sendComposed() {
    if (composeBusy) return;
    composeBusy = true; composeError = ''; composeMessage = '';
    try {
      const buttons = composeButtons
        .filter((button) => button.text.trim() && button.value.trim())
        .map((button) => ({
          text: button.text.trim(),
          row: button.row.trim() === '' ? null : Number(button.row.trim()),
          ...(button.kind === 'url' ? { url: button.value.trim() }
            : button.kind === 'callback' ? { callback_data: button.value.trim() }
            : { copy_text: button.value.trim() })
        }));
      const result = await api<{ ok: boolean; error: string; message_id: number | null; channel: string; recent: ComposeRecent[] }>(
        '/api/admin/owner/telegram/custom-post', {
          method: 'POST',
          body: JSON.stringify({ text: composeText, image_url: composeImage, buttons })
        });
      if (result.recent) composeRecent = result.recent;
      if (result.ok) {
        composeMessage = `پست در ${result.channel} فرستاده شد` + (result.message_id ? ` · شناسه پیام ${fa(result.message_id)}` : '');
        composeText = ''; composeImage = '';
      } else {
        composeError = result.error || 'پست فرستاده نشد';
      }
    } catch (cause) {
      composeError = cause instanceof Error ? cause.message : 'پست فرستاده نشد';
    } finally { composeBusy = false; }
  }

  async function loadBotSyncState() {
    try {
      botSyncState = await api<BotSyncState>('/api/admin/owner/telegram/bot-sync');
    } catch { botSyncState = null; }
  }

  async function generateBotSyncKey() {
    if (botSyncBusy) return;
    botSyncBusy = true; botSyncError = ''; botSyncMessage = '';
    try {
      const result = await api<BotSyncState & { key: string }>('/api/admin/owner/telegram/bot-sync/key', {
        method: 'POST', body: JSON.stringify({})
      });
      botSyncKey = result.key || '';
      botSyncState = { url: result.url, has_key: result.has_key, key_prefix: result.key_prefix, last: result.last };
      botSyncMessage = 'کلید تازه ساخته شد؛ همین حالا کپی‌اش کن، دوباره نشان داده نمی‌شود';
    } catch (cause) {
      botSyncError = cause instanceof Error ? cause.message : 'کلید ساخته نشد';
    } finally { botSyncBusy = false; }
  }

  onMount(async () => {
    loadPanel();
    try {
      await loadSummary(1);
      // Load the bot settings and the capability matrix separately: a failure in one must
      // never stop the other from filling its form (which then looked empty on save).
      const [tgResult, capsResult] = await Promise.allSettled([
        api<TelegramSettings>('/api/admin/owner/telegram'),
        api<CapabilityMatrix>('/api/admin/owner/capabilities')
      ]);
      if (tgResult.status === 'fulfilled') applyTelegram(tgResult.value);
      if (capsResult.status === 'fulfilled') applyCapabilityMatrix(capsResult.value);
      loadBotStatus();
      loadComposeMeta();
      loadBotSyncState();
      if (tgResult.status === 'rejected' && capsResult.status === 'rejected') throw tgResult.reason;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'این بخش فقط برای مالک بازه';
    } finally {
      loading = false;
    }
  });
</script>

<Seo
  title="فضای مالک | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/owner"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="owner" title="فضای مالک"
  description="کار روزمرهٔ محتوا تو بخش «محتوا»ست؛ این‌جا چیز‌های سطح سیستمه: نقش‌ها، لاگ رویداد‌ها و کار‌های سنگین.">
  {#if loading}
    <div class="empty-state">داره فضای مالک رو می‌خونه…</div>
  {:else if error && !summary}
    <div class="empty-state" role="alert">
      {error}
      <a class="btn" href="/admin">برگرد به پنل</a>
    </div>
  {:else if summary}
    <section class="owner-card">
      <div>
        <h2>حساب مالک</h2>
        <p class="row-sub">
          از راه {summary.owner.provider === 'github' ? 'گیت‌هاب' : summary.owner.provider} و شناسهٔ عددی
          <span dir="ltr">{summary.owner.github_id || 'تنظیم نشده'}</span> تعیین می‌شه، نه از ایمیل و نه از نقش.
        </p>
      </div>
      <dl>
        <div><dt>نام کاربری</dt><dd dir="ltr">{summary.owner.github_username || '—'}</dd></div>
        <div><dt>حساب وصل‌شده</dt><dd dir="ltr">{summary.owner.account_username || '—'}</dd></div>
        <div>
          <dt>وضعیت</dt>
          <dd>{summary.owner.authenticated ? 'تأییدشده' : 'هنوز تأیید نشده'}</dd>
        </div>
      </dl>
      {#if !summary.owner.authenticated}
        <p class="hint">
          تا وقتی حساب مالک تأیید نشده، هیچ‌کس نقش مالک نداره. با همون حساب گیت‌هاب یه بار وارد شو
          تا سرور شناسه رو ببینه و نقش رو بذاره.
        </p>
      {/if}
    </section>

    {#if capabilityMatrix}
      <section class="simple-card cap-card">
        <h2>قابلیت‌های ادمین‌ها</h2>
        <p class="hint">هر کلید همون لحظه اثر می‌کنه؛ خاموش کردن یک قابلیت، مسیرهای همون کار رو برای آن نقش یا آن نفر می‌بنده. مالک همیشه همه‌چیز داره و محدود نمی‌شه</p>
        {#if capError}<p class="error" role="alert">{capError}</p>{/if}
        {#if capNotice}<p class="success cap-saved" role="status">{capNotice}</p>{/if}
        <div class="table-wrap cap-wrap">
          <table class="dense cap-table">
            <thead>
              <tr>
                <th>قابلیت</th>
                {#each capabilityMatrix.roles.filter((role) => role.key !== 'owner') as role (role.key)}
                  <th>{role.label}</th>
                {/each}
                <th>
                  فردی
                  <div class="cap-user-pick">
                    <select value={capUserId ?? ''} aria-label="انتخاب کارمند برای قابلیت فردی"
                            onchange={(event) => (capUserId = Number(event.currentTarget.value) || null)}
                            disabled={!capabilityMatrix.users.length}>
                      {#if !capabilityMatrix.users.length}<option value="">کارمندی نیست</option>{/if}
                      {#each capabilityMatrix.users as user (user.id)}
                        <option value={user.id}>{user.display_name} · {user.role_label}</option>
                      {/each}
                    </select>
                  </div>
                </th>
                <th>مالک</th>
              </tr>
            </thead>
            <tbody>
              {#each capabilityMatrix.capabilities as row (row.key)}
                <tr>
                  <td data-label="قابلیت">
                    <span class="row-title">{row.label}</span>
                    <div class="row-sub">{row.description}</div>
                  </td>
                  {#each ['content_admin', 'admin'] as role (role)}
                    <td class="cap-cell" data-label={role.label}>
                      <button class="switch" class:on={Boolean(row.roles[role])} type="button" role="switch"
                              aria-checked={Boolean(row.roles[role])}
                              aria-label={`${row.label} برای ${role === 'admin' ? 'مدیر' : 'مدیر محتوا'}`}
                              disabled={Boolean(capBusy)}
                              onclick={() => toggleCapability('role', row.key, !row.roles[role], role)}>
                        <span class="knob"></span>
                      </button>
                    </td>
                  {/each}
                  <td class="cap-cell" data-label="فردی">
                    {#if capUser}
                      <button class="switch" class:on={Boolean(capUser.effective[row.key])} type="button" role="switch"
                              aria-checked={Boolean(capUser.effective[row.key])}
                              aria-label={`${row.label} برای ${capUser.display_name}`}
                              disabled={Boolean(capBusy)}
                              onclick={() => toggleCapability('user', row.key, !capUser.effective[row.key], undefined, capUser.id)}>
                        <span class="knob"></span>
                      </button>
                      {#if Object.prototype.hasOwnProperty.call(capUser.overrides, row.key)}
                        <small class="row-sub">فردی</small>
                      {/if}
                    {:else}
                      <span class="row-sub">—</span>
                    {/if}
                  </td>
                  <td class="cap-cell" data-label="مالک"><span class="state-pill on">همیشه فعال</span></td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      </section>
    {/if}

    {#if telegram}
      <section class="simple-card tg-card">
        <h2>پست خودکار کانال تلگرام</h2>
        <p class="hint">هر مطلب منتشرشده خودکار به کانال می‌رود. توکن فقط روی سرور نگه داشته می‌شه و هیچ‌جای API برنمی‌گرده</p>
        {#if tgError}<p class="error" role="alert">{tgError}</p>{/if}
        {#if tgMessage}<p class="success" role="status">{tgMessage}</p>{/if}
        {#if tgTest}
          <p class={tgTest.ok ? 'success' : 'error'} role="status">{tgTest.text}</p>
        {/if}
        <div class="check">
          <Switch bind:checked={tgEnabled} label="پست خودکار فعال باشه" />
        </div>
        <div class="field">
          <label for="tg-channel">نام کانال</label>
          <input id="tg-channel" dir="ltr" value={tgChannel} oninput={(event) => (tgChannel = event.currentTarget.value)} placeholder="@ritro_peak یا -100…" />
        </div>
        <div class="field">
          <label for="tg-token">توکن ربات</label>
          <input id="tg-token" dir="ltr" type="password" autocomplete="new-password" value={tgToken} oninput={(event) => (tgToken = event.currentTarget.value)} placeholder={telegram.has_token ? 'توکن ثبت شده' : '123456:ABC…'} />
          <p class="hint">{telegram.has_token ? 'توکن ثبت شده؛ برای عوض کردن، توکن تازه رو وارد کن. خالی بمونه یعنی همون قبلی می‌مونه' : 'هنوز توکنی ثبت نشده'}</p>
        </div>
        <div class="field">
          <label for="tg-proxy">آدرس پروکسی (اختیاری)</label>
          <input id="tg-proxy" dir="ltr" value={tgProxy} oninput={(event) => (tgProxy = event.currentTarget.value)} placeholder="http://127.0.0.1:8080 یا https://…" />
          <p class="hint">پروکسی http و https پشتیبانی می‌شه؛ برای socks باید بستهٔ socks نصب باشه که در این نصب فعال نیست</p>
        </div>
        <div class="field">
          <label for="tg-template">قالب کپشن (اختیاری)</label>
          <textarea id="tg-template" dir="ltr" rows="3" value={tgTemplate} oninput={(event) => (tgTemplate = event.currentTarget.value)} placeholder={"{title} · {kind} · {version}\n{summary}\n{url}"}></textarea>
          <p class="hint">جای‌گذاری‌ها: &#123;title&#125; &#123;kind&#125; &#123;version&#125; &#123;summary&#125; &#123;url&#125; — خالی بمونه یعنی متن پیش‌فرض</p>
        </div>
        <div class="tg-actions">
          <button class="btn" type="button" onclick={saveTelegram} disabled={tgBusy}>ذخیره</button>
          <button class="btn secondary" type="button" onclick={testTelegramConnection} disabled={tgBusy}>تست اتصال</button>
          <button class="btn secondary" type="button" onclick={postTelegramTest} disabled={tgBusy}>پست تست</button>
        </div>
        <div class="bot-status">
          <strong>وضعیت پولر ربات ریت</strong>
          {#if botStatus}
            <p class="hint">
              {botStatus.running ? 'در حال کار' : (botStatus.token_configured ? 'خاموش است' : 'توکنی برای ربات ثبت نشده')}
              {#if botStatus.token_source} · منبع توکن: {botStatus.token_source === 'panel' ? 'پنل' : 'متغیر محیطی'}{/if}
              {#if botStatus.last_ok_iso} · آخرین پاسخ تلگرام: {faWhen(botStatus.last_ok_iso)}{/if}
              {#if botStatus.polls_ok} · {fa(botStatus.polls_ok)} دور بدون خطا{/if}
              {#if botStatus.files_sent} · {fa(botStatus.files_sent)} فایل فرستاده{/if}
              {#if botStatus.library_files} · {fa(botStatus.library_files)} فایل در کتابخانه{/if}
              {#if botStatus.last_error} · آخرین خطا: {botStatus.last_error}{/if}
            </p>
          {:else}
            <p class="hint">وضعیت پولر خوانده نشد.</p>
          {/if}
          {#if botMessage}<p class="hint">{botMessage}</p>{/if}
          <div class="row-actions">
            <button class="btn secondary small" type="button" onclick={loadBotStatus} disabled={botBusy}>به‌روزرسانی وضعیت</button>
            <button class="btn secondary small" type="button" onclick={restartBot} disabled={botBusy}>ری‌استارت ربات</button>
          </div>
        </div>
        <h3>آخرین پست‌ها</h3>
        {#if telegram.outbox.length}
          <div class="table-wrap">
            <table class="dense">
              <thead><tr><th>#</th><th>نوع</th><th>مطلب</th><th>وضعیت</th><th>تلاش</th><th>خطا</th><th>زمان</th></tr></thead>
              <tbody>
                {#each telegram.outbox as row (row.id)}
                  <tr>
                    <td class="row-sub" data-label="#">{fa(row.id)}</td>
                    <td data-label="نوع">{row.kind === 'patch' ? 'تغییرات' : 'مطلب'}</td>
                    <td class="row-sub" data-label="مطلب">{fa(row.listing_id)}</td>
                    <td data-label="وضعیت"><span class="state-pill" class:on={row.status === 'sent'}>{outboxStatus(row.status)}</span></td>
                    <td class="row-sub" data-label="تلاش">{fa(row.attempts)}</td>
                    <td class="row-sub" data-label="خطا">{row.last_error || '—'}</td>
                    <td class="row-sub" data-label="زمان">{row.sent_at ? faWhen(row.sent_at) : row.created_at ? faWhen(row.created_at) : '—'}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {:else}
          <p class="hint">هنوز پستی در نوبت نبوده</p>
        {/if}

        <h3>پست دستی در کانال</h3>
        <p class="hint">متن، عکس اختیاری و دکمه‌های شیشه‌ای؛ مستقیم به {composeChannel || '@Ritro_peak'} می‌رود و توکن همان ربات پست خودکار است</p>
        {#if composeError}<p class="error" role="alert">{composeError}</p>{/if}
        {#if composeMessage}<p class="success" role="status">{composeMessage}</p>{/if}
        <div class="field">
          <label for="compose-text">متن پست</label>
          <textarea id="compose-text" dir="auto" rows="5" value={composeText} oninput={(event) => (composeText = event.currentTarget.value)} placeholder="متن پست کانال…"></textarea>
          <p class="hint">با عکس حداکثر ۱۰۲۴ حرف، بدون عکس حداکثر ۴۰۹۶ حرف</p>
        </div>
        <div class="field">
          <label for="compose-image">آدرس عکس (اختیاری)</label>
          <input id="compose-image" dir="ltr" value={composeImage} oninput={(event) => (composeImage = event.currentTarget.value)} placeholder="https://… یا /assets/…" />
        </div>
        <div class="compose-buttons">
          <span class="label">دکمه‌های زیر پست</span>
          {#each composeButtons as button, index (index)}
            <div class="compose-button-row">
              <input dir="auto" value={button.text} oninput={(event) => updateComposeButton(index, { text: event.currentTarget.value })} placeholder="عنوان دکمه" />
              <select value={button.kind} onchange={(event) => setComposeKind(index, event.currentTarget.value)}>
                <option value="url">لینک</option>
                <option value="callback">کالبک</option>
                <option value="copy">کپی متن</option>
              </select>
              <input dir="ltr" value={button.value} oninput={(event) => updateComposeButton(index, { value: event.currentTarget.value })} placeholder={button.kind === 'url' ? 'https://…' : button.kind === 'callback' ? 'callback_data' : 'متن برای کپی'} />
              <input class="row-no" dir="ltr" value={button.row} oninput={(event) => updateComposeButton(index, { row: event.currentTarget.value })} placeholder="ردیف" title="دکمه‌های هم‌شماره در یک ردیف می‌نشینند" />
              <button class="btn secondary small" type="button" onclick={() => removeComposeButton(index)}>حذف</button>
            </div>
          {/each}
          <button class="btn secondary small" type="button" onclick={addComposeButton}>افزودن دکمه</button>
        </div>
        <div class="compose-preview" aria-label="پیش‌نمایش">
          {#if composeImage.trim()}
            <img class="compose-image" src={composeImage.trim()} alt="" loading="lazy" />
          {/if}
          <p class="compose-text">{composeText.trim() || 'متن پست این‌جا نشان داده می‌شود'}</p>
          {#if composePreviewRows.length}
            <div class="compose-preview-buttons">
              {#each composePreviewRows as row, rowIndex (rowIndex)}
                <div class="compose-preview-row">
                  {#each row as button, buttonIndex (buttonIndex)}
                    <span class="compose-preview-btn">{button.text}</span>
                  {/each}
                </div>
              {/each}
            </div>
          {/if}
        </div>
        <div class="tg-actions">
          <button class="btn" type="button" onclick={sendComposed} disabled={composeBusy || !composeText.trim()}>
            {composeBusy ? 'در حال فرستادن…' : `فرستادن به ${composeChannel || '@Ritro_peak'}`}
          </button>
        </div>
        {#if composeRecent.length}
          <h3>پست‌های دستی اخیر</h3>
          <ul class="compose-recent">
            {#each composeRecent.slice(0, 6) as item, itemIndex (itemIndex)}
              <li>
                <span class="state-pill" class:on={item.ok}>{item.ok ? 'فرستاده شد' : 'ناموفق'}</span>
                <span class="row-sub">{faWhen(item.at)}</span>
                <span class="compose-recent-text">{item.text.slice(0, 90)}{item.text.length > 90 ? '…' : ''}</span>
                {#if item.error}<span class="error">{item.error}</span>{/if}
              </li>
            {/each}
          </ul>
        {/if}

        <h3>همگام‌سازی ربات روی سرور خارجی</h3>
        <p class="hint">ربات روی سرور خارجی با این کلید آرشیو، کتابخانه تلگرام و فهرست فارسی‌سازها را با سایت همگام می‌کند</p>
        {#if botSyncError}<p class="error" role="alert">{botSyncError}</p>{/if}
        {#if botSyncMessage}<p class="success" role="status">{botSyncMessage}</p>{/if}
        {#if botSyncState}
          <p class="hint">نشانی همگام‌سازی: <span dir="ltr">{botSyncState.url}</span></p>
          <p class="hint">
            {#if botSyncState.has_key}کلید ساخته شده (شروع با <span dir="ltr">{botSyncState.key_prefix}</span>)؛ با ساخت کلید تازه، کلید قبلی باطل می‌شود{:else}هنوز کلیدی ساخته نشده{/if}
          </p>
          {#if botSyncState.last && botSyncState.last.at}
            <p class="hint">
              آخرین همگام‌سازی: {faWhen(new Date(botSyncState.last.at * 1000).toISOString())} · آرشیو ورودی {fa(botSyncState.last.archive_in ?? 0)} · خروجی {fa(botSyncState.last.archive_out ?? 0)} · کتابخانه {fa(botSyncState.last.library_out ?? 0)} · فارسی‌ساز {fa(botSyncState.last.listings ?? 0)}
            </p>
          {/if}
          {#if botSyncKey}
            <div class="field">
              <label for="bot-sync-key">کلید همگام‌سازی (فقط همین یک بار نمایش داده می‌شود)</label>
              <input id="bot-sync-key" dir="ltr" readonly value={botSyncKey} />
              <p class="hint">در فایل <span dir="ltr">.env</span> سرور ربات بگذار: <span dir="ltr">RIT_SYNC_URL={botSyncState.url}</span> و <span dir="ltr">RIT_SYNC_KEY=…</span></p>
            </div>
          {/if}
          <div class="tg-actions">
            <button class="btn secondary" type="button" onclick={generateBotSyncKey} disabled={botSyncBusy}>
              {botSyncBusy ? 'در حال ساخت…' : (botSyncState.has_key ? 'ساخت کلید تازه' : 'ساخت کلید همگام‌سازی')}
            </button>
            <button class="btn secondary" type="button" onclick={loadBotSyncState} disabled={botSyncBusy}>به‌روزرسانی وضعیت</button>
          </div>
        {:else}
          <p class="hint">وضعیت همگام‌سازی خوانده نشد.</p>
        {/if}
      </section>
    {/if}

    <section class="block">
      <div class="list-head">
        <h2 class="block-title">کار‌های حساس</h2>
      </div>
      <ul class="danger-list">
        {#each dangerLinks as link (link.href)}
          <li>
            <a href={link.href}>{link.title}</a>
            <span class="row-sub">{link.text}</span>
          </li>
        {/each}
      </ul>
      <p class="hint">هیچ‌کدوم از این‌ها «برگردوندن» نداره؛ ولی هر کدومش تو لاگ پایین با ساعت و نفر ثبت می‌شه</p>
    </section>

    <section class="block">
      <div class="list-head">
        <span class="list-count">{fa(summary.counts.staff ?? summary.staff.length)} نفر · {fa(summary.counts.admins ?? 0)} مدیر و مالک</span>
        <div class="list-tools">
          <a class="btn secondary small" href="/admin/users">مدیریت کاربران</a>
        </div>
      </div>
      {#if summary.staff.length}
        <div class="table-wrap">
          <table class="dense">
            <thead><tr><th>کارمند</th><th>نقش</th><th>ایمیل</th><th>وضعیت</th><th>آخرین ورود</th></tr></thead>
            <tbody>
              {#each summary.staff as person (person.id)}
                <tr>
                  <td data-label="کارمند">
                    <span class="row-title"><bdi dir="auto">{person.display_name || person.username}</bdi></span>
                    <div class="row-sub" dir="ltr">@{person.username}</div>
                  </td>
                  <td data-label="نقش"><span class="state-pill" class:on={person.role !== 'content_admin'}>{person.role_label}</span></td>
                  <td class="row-sub" data-label="ایمیل"><span dir="ltr">{person.email || '—'}</span></td>
                  <td data-label="وضعیت"><span class="state-pill" class:on={person.is_active}>{person.is_active ? 'فعال' : 'غیرفعال'}</span></td>
                  <td class="row-sub" data-label="آخرین ورود">{person.last_login_at ? faDate(person.last_login_at) : 'هرگز'}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {:else}
        <div class="empty-state">
          <p>هنوز کسی جز خودت نقش نگرفته. از «مدیریت کاربران» یه ایمیل به فهرست مدیران اضافه کن</p>
          <a class="btn" href="/admin/users">رفتن به کاربران</a>
        </div>
      {/if}
    </section>

    <section class="block">
      <div class="list-head">
        <span class="list-count">{fa(summary.audit_pagination?.total ?? summary.counts.audit ?? summary.audit.length)} رویداد ثبت‌شده</span>
        <div class="list-tools">
          <a class="link-btn" href="/" target="_blank" rel="noopener">دیدن سایت</a>
        </div>
      </div>
      {#if summary.audit.length}
        <div class="table-wrap">
          <table class="dense">
            <thead><tr><th>ساعت</th><th>چه کسی</th><th>کار</th><th></th></tr></thead>
            <tbody>
              {#each summary.audit as row (row.id)}
                <tr>
                  <td class="row-sub" data-label="ساعت">{faWhen(row.at)}</td>
                  <td class="row-sub" data-label="چه کسی">{row.actor}</td>
                  <td data-label="کار">{actionLabel(row.action)}</td>
                  <td>
                    <div class="row-actions">
                      <button class="link-btn" type="button" onclick={() => (openAudit = openAudit === row.id ? null : row.id)} aria-expanded={openAudit === row.id}>
                        {openAudit === row.id ? 'بستن' : 'جزئیات'}
                      </button>
                    </div>
                  </td>
                </tr>
                {#if openAudit === row.id}
                  <tr class="detail">
                    <td colspan="4">
                      <div class="detail-grid">
                        <div class="row-sub">
                          کد رویداد: <span dir="ltr">{row.action}</span>
                          {#if row.ip} · آی‌پی: <span dir="ltr">{row.ip}</span>{/if}
                          {#if row.actor_id} · شناسهٔ کاربر: {fa(row.actor_id)}{/if}
                        </div>
                        {#if row.detail}<p class="row-sub">توضیح: <span dir="ltr">{row.detail}</span></p>{/if}
                      </div>
                    </td>
                  </tr>
                {/if}
              {/each}
            </tbody>
          </table>
        </div>
        <Pager
          page={summary.audit_pagination?.page ?? auditPage}
          pages={summary.audit_pagination?.pages ?? 1}
          total={summary.audit_pagination?.total ?? summary.audit.length}
          perPage={summary.audit_pagination?.per_page ?? 15}
          onpage={(next) => loadSummary(next)}
        />
      {:else}
        <div class="empty-state">
          <p>هنوز رویدادی ثبت نشده. اولین کاری که تو پنل بکنی، همین‌جا با ساعت و نفر می‌نشینه</p>
        </div>
      {/if}
    </section>
  {/if}
</AdminShell>

<style>
  .owner-card{border:0;border-radius:0;padding:var(--s4);display:grid;gap:var(--s3);margin-bottom:var(--s5)}
  .owner-card h2{font-size:var(--fs-h3);margin:0 0 2px}
  .owner-card dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:var(--s3);margin:0}
  .owner-card dl div{border-top:0;padding-top:var(--s2)}
  .owner-card dt{font-size:var(--fs-cap);color:var(--w-56);margin-bottom:2px}
  .owner-card dd{margin:0;font-size:var(--fs-meta)}
  .block{margin-top:var(--s5)}
  .block-title{font-size:var(--fs-h3);margin:0}
  .danger-list{list-style:none;margin:0;padding:0;display:grid;gap:0}
  .danger-list li{display:grid;gap:2px;padding:8px 0;border-bottom:0}
  .danger-list a{font-size:var(--fs-meta);font-weight:600;color:var(--ink)}
  .danger-list a:hover{color:var(--accent,var(--ink))}
  .danger-list .row-sub{font-size:var(--fs-cap);color:var(--w-56)}
  .tg-card{margin-bottom:var(--s5)}
  .bot-status{margin:var(--s4) 0;padding-top:var(--s3);border-top:0;display:grid;gap:6px;justify-items:start}
  .tg-card h3{font-size:var(--fs-meta);font-weight:600;margin:var(--s4) 0 var(--s2)}
  .tg-actions{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s2)}
  .compose-buttons{display:grid;gap:8px;margin-bottom:var(--s3)}
  .compose-buttons .label{font-size:var(--fs-cap);color:var(--w-56)}
  .compose-button-row{display:grid;grid-template-columns:1.2fr 90px 2fr 64px auto;gap:6px;align-items:center}
  .compose-button-row input,.compose-button-row select{min-width:0}
  .compose-button-row .row-no{text-align:center}
  .compose-preview{background:var(--paper);border:0;border-radius:0;padding:12px;display:grid;gap:8px;margin:0 0 var(--s3)}
  .compose-image{max-width:100%;max-height:220px;object-fit:cover;border:0;border-radius:0}
  .compose-text{margin:0;white-space:pre-wrap;color:var(--ink);font-size:var(--fs-meta);line-height:1.8}
  .compose-preview-buttons{display:grid;gap:6px}
  .compose-preview-row{display:flex;gap:6px;flex-wrap:wrap}
  .compose-preview-btn{background:var(--surface-3);border:0;border-radius:0;padding:6px 10px;font-size:var(--fs-cap);color:var(--ink)}
  .compose-recent{list-style:none;margin:0;padding:0;display:grid;gap:6px}
  .compose-recent li{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
  .compose-recent-text{font-size:var(--fs-cap);color:var(--w-72);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
  @media (max-width:720px){.compose-button-row{grid-template-columns:1fr 1fr;}.compose-button-row .row-no{max-width:80px}}
  .check{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-72);min-height:var(--tap);margin-bottom:var(--s2)}
  .check input{width:16px;height:16px;min-height:0;accent-color:var(--accent,var(--ink))}
  .simple-card{margin-top:var(--s4)}
  .cap-card{margin-bottom:var(--s5)}
  .cap-card h2{font-size:var(--fs-h3);margin:0 0 4px}
  .cap-saved{font-size:var(--fs-cap);color:var(--w-56);margin:0 0 var(--s2)}
  .cap-table td{vertical-align:top}
  .cap-cell{white-space:nowrap}
  .cap-user-pick{margin-top:4px}
  .cap-user-pick select{min-height:28px;width:auto;max-width:190px;padding:0 6px;font-size:var(--fs-cap)}
  .switch{width:38px;height:22px;border:0;border-radius:0;background:var(--surface-3);padding:2px;display:inline-flex;align-items:center;justify-content:flex-start;cursor:pointer;vertical-align:middle}
  .switch .knob{width:16px;height:16px;border-radius:0;background:var(--w-56);display:block}
  .switch.on{background:var(--accent,var(--ink));justify-content:flex-end}
  .switch.on .knob{background:var(--surface-2)}
  .switch:disabled{opacity:.4;cursor:wait}
</style>
