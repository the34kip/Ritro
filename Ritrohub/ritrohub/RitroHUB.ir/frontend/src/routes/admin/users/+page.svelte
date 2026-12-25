<script lang="ts">
  /**
   * /admin/users — people and roles, in the panel's list shape. Owner only.
   *
   * A row opens into everything about one account: the email and whether it is verified,
   * the role with its save, enable/disable, and the sign-in sessions with their own close
   * buttons. The admin-email allowlist sits above the list in one collapsible block: an
   * address there becomes «مدیر محتوا» the moment an account with that verified email exists.
   *
   * The server enforces every move here; this page only draws what it may do.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import { page as appPage } from '$app/state';
  import GroupsPanel from '$lib/components/admin/GroupsPanel.svelte';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type AdminUser = {
    id: number; email: string | null; username: string; display_name: string;
    role: 'member' | 'content_admin' | 'admin' | 'owner';
    role_label?: string; is_active: boolean; is_trusted: boolean; email_verified: boolean;
    comment_muted?: boolean; level?: number; show_level?: boolean; is_new?: boolean;
    is_pro?: boolean; is_pro_flag?: boolean; pro_expires_at?: string | null;
    last_login_at: string | null; created_at: string;
  };
  type Role = Exclude<AdminUser['role'], 'owner'>;
  type AllowlistItem = { id: number; email: string; created_at: string };
  type UserSession = { id: number; created_at: string; expires_at: string; expired: boolean };

  const roleOptions: { value: Role; label: string }[] = [
    { value: 'member', label: 'کاربر' },
    { value: 'content_admin', label: 'مدیر محتوا' },
    { value: 'admin', label: 'مدیر' }
  ];
  const roleLabel = (role: string) =>
    role === 'owner' ? 'مالک' : roleOptions.find((option) => option.value === role)?.label ?? role;

  let currentUserId = $state<number | null>(null);
  let users = $state<AdminUser[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let roleCounts = $state<Record<string, number>>({ all: 0 });
  let allowlist = $state<AllowlistItem[]>([]);
  let newAdminEmail = $state('');
  let allowlistBusy = $state(false);
  let roleDrafts = $state<Record<number, Role>>({});
  let query = $state('');
  let loading = $state(true);
  let searching = $state(false);
  let busyId = $state<number | null>(null);
  let proExpiry = $state<Record<number, string>>({});
  let proBusy = $state<number | null>(null);
  let openId = $state<number | null>(null);
  let sessionsOpenId = $state<number | null>(null);
  let sessions = $state<UserSession[]>([]);
  let sessionsBusy = $state(false);
  let error = $state('');
  let notice = $state('');

  let roleFilter = $state('all');

  onMount(async () => {
    loadPanel();
    try {
      const me = await api<{ user: { id: number; role: string } }>('/api/auth/me');
      if (me.user.role !== 'owner') throw new Error('این بخش فقط برای مالک بازه');
      currentUserId = me.user.id;
      await Promise.all([loadUsers(), loadAllowlist()]);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'کاربرا نیامد؛ صفحه رو یه بار دیگه باز کن';
    } finally {
      loading = false;
    }
  });

  async function loadUsers(nextPage = page) {
    searching = true;
    error = '';
    try {
      const params = new URLSearchParams({ q: query.trim(), page: String(nextPage), per_page: '30' });
      if (roleFilter !== 'all') params.set('role', roleFilter);
      const result = await api<{ items: AdminUser[]; total: number; pages: number; page: number; role_counts?: Record<string, number> }>(
        `/api/admin/users?${params.toString()}`);
      users = result.items ?? [];
      page = result.page ?? nextPage;
      pages = result.pages ?? 1;
      total = result.total ?? users.length;
      const counts: Record<string, number> = { all: 0 };
      for (const [key, value] of Object.entries(result.role_counts ?? {})) {
        counts[key] = Number(value || 0);
        counts.all += Number(value || 0);
      }
      roleCounts = counts;
      roleDrafts = Object.fromEntries(users.filter((item) => item.role !== 'owner').map((item) => [item.id, item.role as Role]));
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست کاربرا نیامد؛ یه بار دیگه بزن';
    } finally {
      searching = false;
    }
  }

  function changeRoleFilter(value: string) {
    roleFilter = value;
    loadUsers(1);
  }

  async function loadAllowlist() {
    const result = await api<{ items: AllowlistItem[] }>('/api/admin/admin-email-allowlist');
    allowlist = result.items ?? [];
  }

  async function addAllowlistEntry(event: SubmitEvent) {
    event.preventDefault();
    const email = newAdminEmail.trim().toLowerCase();
    if (!email) return;
    if (!window.confirm(`ایمیل ${email} بره تو فهرست مدیر های مجاز؟ اگه حسابی با این ایمیل تأیید شده باشه، همون لحظه می شه مدیر محتوا`)) return;
    allowlistBusy = true;
    error = '';
    notice = '';
    try {
      const result = await api<{ promoted_now: boolean }>('/api/admin/admin-email-allowlist', {
        method: 'POST', body: JSON.stringify({ email })
      });
      newAdminEmail = '';
      await Promise.all([loadAllowlist(), loadUsers()]);
      notice = result.promoted_now ? 'ایمیل اضافه شد و حساب تأییدشده مدیر محتوا شد' : 'ایمیل اضافه شد؛ بعد از ورود و تأیید ایمیل ارتقا پیدا می کنه';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ایمیل اضافه نشد؛ یه بار دیگه بزن';
    } finally {
      allowlistBusy = false;
    }
  }

  async function removeAllowlistEntry(entry: AllowlistItem) {
    if (!window.confirm(`ایمیل ${entry.email} از فهرست مدیر های مجاز بره بیرون؟ اگه اون حساب نقش مدیر محتوا داشته باشه، برمی گرده به کاربر`)) return;
    allowlistBusy = true;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/admin-email-allowlist/${entry.id}`, { method: 'DELETE' });
      await Promise.all([loadAllowlist(), loadUsers()]);
      notice = 'ایمیل از فهرست مدیر های مجاز برداشته شد';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ایمیل برداشته نشد؛ یه بار دیگه بزن';
    } finally {
      allowlistBusy = false;
    }
  }

  function setRoleDraft(id: number, event: Event) {
    const value = (event.currentTarget as HTMLSelectElement).value as Role;
    if (roleOptions.some((option) => option.value === value)) roleDrafts = { ...roleDrafts, [id]: value };
  }

  async function saveRole(item: AdminUser) {
    const role = roleDrafts[item.id];
    if (!role || role === item.role) return;
    if (!window.confirm(`نقش «${item.username}» بشه «${roleLabel(role)}»؟ دسترسیهاش همون لحظه عوض می شه`)) return;
    busyId = item.id;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/users/${item.id}`, { method: 'PATCH', body: JSON.stringify({ role }) });
      users = users.map((user) => user.id === item.id ? { ...user, role } : user);
      notice = `نقش ${item.username} عوض شد`;
      await loadUsers(page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'نقش عوض نشد؛ یه بار دیگه بزن';
      roleDrafts = { ...roleDrafts, [item.id]: item.role as Role };
    } finally {
      busyId = null;
    }
  }

  async function open(user: AdminUser) {
    openId = openId === user.id ? null : user.id;
    if (openId === null) { sessionsOpenId = null; sessions = []; }
  }

  async function openSessions(item: AdminUser) {
    sessionsBusy = true;
    error = '';
    try {
      const result = await api<{ items: UserSession[] }>(`/api/admin/users/${item.id}/sessions`);
      sessions = result.items ?? [];
      sessionsOpenId = item.id;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'نشست های کاربر نیامد؛ یه بار دیگه بزن';
    } finally {
      sessionsBusy = false;
    }
  }

  async function revokeSession(item: AdminUser, session: UserSession) {
    if (!window.confirm(`نشست شمارهٔ ${session.id} برای «${item.username}» بسته بشه؟`)) return;
    sessionsBusy = true;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/users/${item.id}/sessions/${session.id}`, { method: 'DELETE' });
      sessions = sessions.filter((entry) => entry.id !== session.id);
      notice = 'نشست بسته شد';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'نشست بسته نشد؛ یه بار دیگه بزن';
    } finally {
      sessionsBusy = false;
    }
  }

  async function revokeAllSessions(item: AdminUser) {
    if (!window.confirm(`همهٔ نشست های «${item.username}» بسته بشن؟ ممکنه از همهٔ دستگاه هاش بیرون بیفته`)) return;
    sessionsBusy = true;
    error = '';
    notice = '';
    try {
      const result = await api<{ revoked_count: number }>(`/api/admin/users/${item.id}/sessions`, { method: 'DELETE' });
      sessions = [];
      notice = `${fa(result.revoked_count)} نشست بسته شد`;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'نشست ها بسته نشدن؛ یه بار دیگه بزن';
    } finally {
      sessionsBusy = false;
    }
  }

  async function toggleActive(item: AdminUser) {
    const next = !item.is_active;
    const prompt = next
      ? `حساب «${item.username}» دوباره فعال بشه؟`
      : `حساب «${item.username}» غیرفعال بشه؟ همهٔ نشست های فعلی اش هم بسته می شن`;
    if (!window.confirm(prompt)) return;
    busyId = item.id;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/users/${item.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: next }) });
      users = users.map((user) => user.id === item.id ? { ...user, is_active: next } : user);
      notice = next ? 'حساب فعال شد' : 'حساب غیرفعال شد و نشست هاش بسته شدن';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت حساب عوض نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  function proDateValue(item: AdminUser): string {
    if (proExpiry[item.id] !== undefined) return proExpiry[item.id];
    const raw = String(item.pro_expires_at || '');
    return raw ? raw.slice(0, 10) : '';
  }

  async function setPro(item: AdminUser, enabled: boolean) {
    const expiry = proDateValue(item).trim();
    const question = enabled
      ? `حساب «${item.username}» پرو بشه؟${expiry ? ` تا پایان ${expiry}` : ' بدون تاریخ پایان'}`
      : `وضعیت پرو از حساب «${item.username}» برداشته بشه؟`;
    if (!window.confirm(question)) return;
    proBusy = item.id; error = ''; notice = '';
    try {
      const result = await api<{ is_pro: boolean; pro_expires_at: string | null }>(`/api/admin/owner/users/${item.id}/pro`, {
        method: 'PATCH', body: JSON.stringify({ enabled, expires_at: enabled ? (expiry || null) : null })
      });
      users = users.map((user) => user.id === item.id
        ? { ...user, is_pro: Boolean(result.is_pro), is_pro_flag: Boolean(result.is_pro), pro_expires_at: result.pro_expires_at }
        : user);
      notice = enabled ? 'وضعیت پرو ذخیره شد' : 'پرو از حساب برداشته شد';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت پرو عوض نشد؛ یه بار دیگه بزن';
    } finally {
      proBusy = null;
    }
  }

  function dateLabel(value: string | null) {
    if (!value) return 'هرگز';
    return faDate(value) || '—';
  }
  function dateTimeLabel(value: string) {
    return faDate(value) || '—';
  }
  let tab = $derived(appPage.url.searchParams.get('tab') === 'groups' ? 'groups' : 'users');
</script>

<Seo
  title="مدیریت کاربران | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin/users"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="users" title="کاربران و نقش ها"
  description="با عوض کردن نقش یا غیرفعال کردن حساب، دسترسی ها همون لحظه عوض می شن. نقش مالک از شناسهٔ گیت هابِ مالک می آد و از این صفحه عوض نمی شه.">
  <nav class="admin-tabs" aria-label="بخش های کاربران">
    <a class="chip" class:active={tab !== 'groups'} href="/admin/users">کاربران</a>
    <a class="chip" class:active={tab === 'groups'} href="/admin/users?tab=groups">گروه های بارگذاری</a>
  </nav>
{#if tab === 'groups'}
    <GroupsPanel />
  {:else}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if loading}
    <div class="empty-state">داره دسترسی و کاربرا رو چک می کنه…</div>
  {:else if error && !users.length}
    <div class="empty-state" role="alert">
      {error}
      <a class="btn" href="/admin">برگرد به پنل</a>
    </div>
  {:else}
    <details class="allowlist">
      <summary>فهرست ایمیل مدیران مجاز ({fa(allowlist.length)})</summary>
      <p class="hint">
        ایمیلی که این جا می ذاری، حساب تأییدشده اش همون لحظه «مدیر محتوا» می شه.
        این فهرست به تنهایی کسی رو مالک نمی کنه.
      </p>
      <form class="allowlist-form" onsubmit={addAllowlistEntry}>
        <label for="admin-allowlist-email">ایمیل مدیر تازه</label>
        <div class="allowlist-input">
          <input id="admin-allowlist-email" type="email" bind:value={newAdminEmail} maxlength="320" required placeholder="name@ritrohub.ir" dir="ltr" />
          <button class="btn small" type="submit" disabled={allowlistBusy}>{allowlistBusy ? 'داره ثبت می شه…' : 'افزودن ایمیل'}</button>
        </div>
      </form>
      {#if allowlist.length}
        <ul class="allowlist-rows">
          {#each allowlist as entry (entry.id)}
            <li>
              <span dir="ltr">{entry.email}</span>
              <span class="row-sub">ثبت: {dateLabel(entry.created_at)}</span>
              <button class="link-btn" type="button" disabled={allowlistBusy} onclick={() => removeAllowlistEntry(entry)}>از فهرست بردار</button>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="hint">هنوز ایمیلی اضافه نشده</p>
      {/if}
    </details>

    <div class="list-head">
      <span class="list-count">{fa(total)} کاربر</span>
      <div class="filters">
        {#each [['all', 'همه'], ['member', 'کاربر'], ['content_admin', 'مدیر محتوا'], ['admin', 'مدیر'], ['owner', 'مالک']] as [value, label]}
          <button class="chip" class:active={roleFilter === value} type="button" onclick={() => changeRoleFilter(value)}>
            {label} <small>{fa(roleCounts[value] ?? 0)}</small>
          </button>
        {/each}
      </div>
      <form class="list-tools" onsubmit={(event) => { event.preventDefault(); loadUsers(1); }}>
        <label class="list-search">
          <input type="search" bind:value={query} maxlength="100" placeholder="ایمیل یا نام کاربری…" aria-label="جست وجوی کاربر" />
        </label>
        <button class="btn secondary small" type="submit" disabled={searching}>{searching ? 'داره می گرده…' : 'جست وجو'}</button>
      </form>
    </div>

    {#if searching}
      <div class="empty-state">کاربرا دارن میاد…</div>
    {:else if !users.length}
      <div class="empty-state">
        {#if query.trim()}
          <p>با «{query.trim()}» کاربری پیدا نشد.</p>
          <button class="btn secondary small" type="button" onclick={() => { query = ''; loadUsers(1); }}>جست وجو رو پاک کن</button>
        {:else}
          <p>با این نقش کاربری نیست</p>
          <button class="btn secondary small" type="button" onclick={() => changeRoleFilter('all')}>همهٔ کاربرا</button>
        {/if}
      </div>
    {:else}
      <div class="table-wrap">
        <table class="dense">
          <thead>
            <tr><th>کاربر</th><th>نقش</th><th>لول</th><th>وضعیت</th><th>آخرین ورود</th><th></th></tr>
          </thead>
          <tbody>
            {#each users as item (item.id)}
              <tr>
                <td data-label="کاربر">
                  <button class="row-title as-link" type="button" onclick={() => open(item)} aria-expanded={openId === item.id}>
                    <bdi dir="auto">{item.display_name || item.username}</bdi>
                  </button>
                  <div class="row-sub" dir="ltr">@{item.username}</div>
                </td>
                <td data-label="نقش"><span class="state-pill" class:on={item.role !== 'member'}>{roleLabel(item.role)}</span></td>
                <td class="row-sub" data-label="لول">لول {fa(item.level || 1)}</td>
                <td data-label="وضعیت">
                  <span class="state-pill" class:on={item.is_active}>{item.is_active ? 'فعال' : 'غیرفعال'}</span>
                  {#if item.is_pro}<span class="state-pill on">پرو</span>{/if}
                  {#if item.comment_muted}<span class="state-pill muted-pill">بی صدا</span>{/if}
                  {#if item.is_new}<span class="state-pill muted-pill">حساب تازه</span>{/if}
                </td>
                <td class="row-sub" data-label="آخرین ورود">{dateLabel(item.last_login_at)}</td>
                <td>
                  <div class="row-actions">
                    <button class="link-btn" type="button" onclick={() => open(item)}>{openId === item.id ? 'بستن' : 'جزئیات'}</button>
                  </div>
                </td>
              </tr>
              {#if openId === item.id}
                <tr class="detail">
                  <td colspan="6">
                    <div class="detail-grid">
                      <div class="facts">
                        <span>ایمیل: <span dir="ltr">{item.email || '—'}</span></span>
                        <span>تأیید ایمیل: {item.email_verified ? 'شده' : 'نشده'}</span>
                        <span>ثبت: {dateLabel(item.created_at)}</span>
                        <span>نمایش لول: {item.show_level === false ? 'پنهان در صفحهٔ عمومی' : 'روشن'}</span>
                        {#if item.is_trusted}<span>کاربر ویژه</span>{/if}
                        <span>پرو: {item.is_pro ? 'فعال' : 'غیرفعال'}{#if item.pro_expires_at} · تا {dateLabel(item.pro_expires_at)}{/if}</span>
                      </div>

                      <div class="pro-control">
                        <label class="role-pick">
                          پایان پرو (اختیاری)
                          <input type="date" value={proDateValue(item)}
                                 oninput={(event) => (proExpiry = { ...proExpiry, [item.id]: (event.currentTarget as HTMLInputElement).value })}
                                 disabled={proBusy === item.id} />
                        </label>
                        {#if item.is_pro}
                          <button class="btn small" type="button" disabled={proBusy === item.id} onclick={() => setPro(item, true)}>تمدید پرو</button>
                          <button class="btn secondary small" type="button" disabled={proBusy === item.id} onclick={() => setPro(item, false)}>پرو رو بردار</button>
                        {:else}
                          <button class="btn small" type="button" disabled={proBusy === item.id} onclick={() => setPro(item, true)}>پرو کن</button>
                        {/if}
                        <p class="hint">پرو فقط با حساب مالک داده می شود؛ تاریخ خالی یعنی بدون پایان.</p>
                      </div>

                      {#if item.id === currentUserId}
                        <p class="hint">این حساب خودته؛ نقش و وضعیتش از این صفحه عوض نمی شه</p>
                      {:else if item.role === 'owner'}
                        <p class="hint">نقش مالک با شناسهٔ گیت هاب تعیین می شه، نه از این صفحه</p>
                      {:else}
                        <div class="row-actions">
                          <label class="role-pick">
                            نقش تازه
                            <select value={roleDrafts[item.id] ?? item.role}
                                    onchange={(event) => setRoleDraft(item.id, event)}
                                    disabled={busyId === item.id}>
                              {#each roleOptions as option (option.value)}<option value={option.value}>{option.label}</option>{/each}
                            </select>
                          </label>
                          <button class="btn small" type="button" disabled={busyId === item.id || (roleDrafts[item.id] ?? item.role) === item.role}
                                  onclick={() => saveRole(item)}>ذخیرهٔ نقش</button>
                          <button class="btn secondary small" type="button" disabled={busyId === item.id} onclick={() => toggleActive(item)}>
                            {item.is_active ? 'غیرفعالش کن' : 'فعالش کن'}
                          </button>
                        </div>
                      {/if}

                      {#if item.id !== currentUserId}
                        <div class="row-actions">
                          <button class="btn secondary small" type="button" disabled={sessionsBusy} onclick={() => openSessions(item)}>
                            {sessionsBusy && sessionsOpenId === item.id ? 'داره میاد…' : 'نشست های ورود'}
                          </button>
                        </div>
                        {#if sessionsOpenId === item.id}
                          <div class="session-panel">
                            {#if sessions.length}
                              {#each sessions as session (session.id)}
                                <div class="session-row">
                                  <span>نشست #{fa(session.id)}</span>
                                  <span class="row-sub">ساخت: {dateTimeLabel(session.created_at)} · تموم می شه: {dateTimeLabel(session.expires_at)}</span>
                                  <span class="state-pill" class:on={!session.expired}>{session.expired ? 'منقضی' : 'فعال'}</span>
                                  <button class="link-btn" type="button" disabled={sessionsBusy} onclick={() => revokeSession(item, session)}>ببند</button>
                                </div>
                              {/each}
                            {:else}
                              <p class="hint">این حساب نشستی نداره</p>
                            {/if}
                            <div class="row-actions">
                              <button class="btn secondary small" type="button" disabled={sessionsBusy || !sessions.length} onclick={() => revokeAllSessions(item)}>
                                همهٔ نشست ها رو ببند
                              </button>
                            </div>
                            <p class="hint">نشست های منقضی هم نشون داده می شن؛ بستن، فقط توکن های ثبت شده رو پاک می کنه</p>
                          </div>
                        {/if}
                      {/if}
                    </div>
                  </td>
                </tr>
              {/if}
            {/each}
          </tbody>
        </table>
      </div>
      <Pager {page} {pages} {total} perPage={30} onpage={(next) => loadUsers(next)} />
    {/if}
  {/if}

  {/if}
</AdminShell>

<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .allowlist{border:0;border-radius:0;padding:var(--s3) var(--s4);margin-bottom:var(--s4)}
  .allowlist summary{cursor:pointer;font-size:var(--fs-cap);color:var(--w-72)}
  .allowlist summary:hover{color:var(--ink)}
  .allowlist-form{margin-top:var(--s3)}
  .allowlist-form label{display:block;font-size:var(--fs-cap);color:var(--w-56);margin-bottom:4px}
  .allowlist-input{display:flex;gap:var(--s2);flex-wrap:wrap;max-width:460px}
  .allowlist-input input{flex:1;min-width:180px}
  .allowlist-rows{list-style:none;margin:var(--s3) 0 0;padding:0;display:grid}
  .allowlist-rows li{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap;padding:6px 0;border-top:0;font-size:var(--fs-meta)}
  .allowlist-rows li .row-sub{margin-inline-start:auto}
  .facts{display:flex;gap:var(--s3);flex-wrap:wrap;font-size:var(--fs-cap);color:var(--w-56)}
  .role-pick{display:inline-flex;align-items:center;gap:var(--s2);font-size:var(--fs-cap);color:var(--w-56)}
  .role-pick select{min-height:32px;width:auto;min-width:150px;padding:0 8px;font-size:var(--fs-cap)}
  .pro-control{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;border-top:0;padding-top:var(--s3)}
  .pro-control input[type=date]{min-height:32px;width:auto}
  .session-panel{border:0;border-radius:0;padding:var(--s3);display:grid;gap:var(--s2)}
  .session-row{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;padding:6px 0;border-top:0;font-size:var(--fs-cap)}
  .session-row:first-child{border-top:0}
  .session-row .row-sub{margin-inline-end:auto}
</style>
