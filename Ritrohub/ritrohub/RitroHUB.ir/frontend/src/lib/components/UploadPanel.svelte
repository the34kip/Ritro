<script lang="ts">
  /**
   * /upload — upload gated by an approved group (release 79).
   *
   * The page walks a signed-in account through the steps: no group yet -> submit the
   * group form -> pending approval -> approved/can upload. Only members of an approved
   * group (or staff) see the upload form; the server checks the same rule again on
   * every publish and image upload request.
   */
  import { onMount } from 'svelte';
  import { api, ApiError, type SourceSite } from '$lib/api';
  import DownloadForm from '$lib/components/DownloadForm.svelte';

  type GroupState = {
    state: string; can_upload: boolean; is_staff?: boolean; message: string;
    step: number; steps: { n: number; label: string; hint: string; done: boolean; active: boolean }[];
    group: {
      id: number; name: string; description: string; link: string; status: string;
      status_label: string; moderation_note: string;
      page_url?: string;
      appearance?: { logo?: string; banner?: string; accent?: string; background?: string };
      members: { user_id: number; username: string; display_name: string; role: string }[];
    } | null;
  };

  let me = $state<GroupState | null>(null);
  let user = $state<any>(null);
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busy = $state(false);
  let formKey = $state(0);
  let sources = $state<SourceSite[]>([]);

  let name = $state('');
  let description = $state('');
  let link = $state('');
  let memberUsername = $state('');
  let memberBusy = $state(false);

  let group = $derived(me?.group ?? null);
  let isLeader = $derived(Boolean(user && group?.members?.some((m) => m.role === 'leader' && m.user_id === Number(user.id))));

  onMount(async () => {
    try {
      const session = await api<{ user: any }>('/api/auth/me');
      user = session.user ?? null;
    } catch { user = null; }
    await loadState();
    if (user) await loadSources();
    loading = false;
  });

  async function loadState() {
    try {
      me = await api<GroupState>('/api/upload-groups/me');
    } catch (cause) {
      me = null;
      if (cause instanceof ApiError && cause.status !== 401) {
        error = cause.message || 'وضعیت گروه نیامد؛ یه بار دیگه بزن';
      }
    }
  }

  async function loadSources() {
    try {
      const result = await api<{ items: SourceSite[] }>('/api/sources');
      sources = result.items ?? [];
    } catch { sources = []; }
  }

  async function submitGroup(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    busy = true; error = ''; notice = '';
    try {
      const result = await api<{ message: string; me?: GroupState }>('/api/upload-groups', {
        method: 'POST', body: JSON.stringify({ name: name.trim(), description: description.trim(), link: link.trim() })
      });
      notice = result.message || 'گروه ثبت شد و رفت برای تأیید مدیر.';
      name = ''; description = ''; link = '';
      if (result.me) me = result.me; else await loadState();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ثبت گروه انجام نشد؛ یه بار دیگه بزن';
    } finally {
      busy = false;
    }
  }

  async function addMember(event: SubmitEvent) {
    event.preventDefault();
    if (!group || memberBusy) return;
    const username = memberUsername.trim();
    if (!username) return;
    memberBusy = true; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/upload-groups/${group.id}/members`, {
        method: 'POST', body: JSON.stringify({ username })
      });
      notice = result.message || 'عضو اضافه شد.';
      memberUsername = '';
      await loadState();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اضافه کردن عضو انجام نشد؛ یه بار دیگه بزن';
    } finally {
      memberBusy = false;
    }
  }

  async function removeMember(userId: number) {
    if (!group) return;
    error = ''; notice = '';
    try {
      await api(`/api/upload-groups/${group.id}/members/${userId}`, { method: 'DELETE' });
      notice = 'عضو از گروه برداشته شد.';
      await loadState();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'برداشتن عضو انجام نشد؛ یه بار دیگه بزن';
    }
  }

  async function publish(payload: any) {
    busy = true; error = ''; notice = '';
    const { patches = [], ...fields } = payload;
    try {
      const result = await api<{ listing: any; message: string }>('/api/downloads/publish', {
        method: 'POST', body: JSON.stringify(fields)
      });
      notice = result.message || 'مطلب ثبت شد و در صف بررسی قرار گرفت.';
      formKey += 1;
      return undefined;
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'ثبت مطلب انجام نشد؛ یه بار دیگه بزن';
      const field = cause instanceof ApiError ? cause.field : '';
      if (!field) error = message;
      return { error: message, field };
    } finally {
      busy = false;
    }
  }
</script>



<div class="upload-panel">
  <div class="simple-card ai-rule" role="note">
    <strong>قانون هوش مصنوعی</strong>
    <p>بازیها و پروژههایی که کدشان با کمک هوش مصنوعی نوشته شده اشکالی ندارند، ولی مدلها، رابط کاربری (UI) و تصاویر نباید با هوش مصنوعی ساخته شده باشند.</p>
    <p class="small muted">اگر تصاویر یا UI این پروژه با هوش مصنوعی ساخته شده، در فرم پایین تیکش را بزن؛ بررسی خودکار هم تصاویر را میبیند و مطلب علامتخورده را مدیر بررسی میکند. <a href="/rules#ai">قوانین کامل</a></p>
  </div>
  
  {#if loading}
    <div class="empty-state">داره وضعیت گروه رو می‌گیره…</div>
  {:else if !user}
    <div class="empty-state">
      <p>برای ثبت گروه و بارگذاری باید وارد حسابت بشی.</p>
      <a class="btn" href="/auth">ورود به حساب</a>
    </div>
  {:else if me}
    <nav class="up-steps" aria-label="مرحله‌های بارگذاری">
      {#each me.steps as step (step.n)}
        <div class="up-step" class:done={step.done} class:active={step.active}>
          <span class="up-n">{step.n}</span>
          <span class="up-copy"><strong>{step.label}</strong><small>{step.hint}</small></span>
        </div>
      {/each}
    </nav>

    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if notice}<p class="success" role="status">{notice}</p>{/if}

    {#if group}
      <section class="up-group">
        <header class="up-group-head">
          <h2>{group.name}</h2>
          <span class="up-head-actions">
            {#if group.status === 'approved'}<a class="up-page-link" href={group.page_url || `/group/${group.id}`}>صفحهٔ گروه</a>{/if}
            <span class="up-pill" class:on={group.status === 'approved'}>{group.status_label}</span>
          </span>
        </header>
        {#if group.description}<p class="up-desc">{group.description}</p>{/if}
        {#if group.link}<p class="up-meta">لینک: <a href={group.link} target="_blank" rel="noopener noreferrer" dir="ltr">{group.link}</a></p>{/if}
        {#if group.status === 'rejected' && group.moderation_note}
          <p class="up-reject">دلیل رد: {group.moderation_note}</p>
        {/if}
        <div class="up-members">
          <h3>اعضای گروه ({group.members.length.toLocaleString('fa-IR')})</h3>
          <ul>
            {#each group.members as member (member.user_id)}
              <li>
                <span>{member.display_name || member.username}{#if member.role === 'leader'} <small>(سرگروه)</small>{/if}</span>
                {#if isLeader && member.role !== 'leader'}
                  <button class="link-btn" type="button" onclick={() => removeMember(member.user_id)}>برداشتن</button>
                {/if}
              </li>
            {/each}
          </ul>
          {#if isLeader && group.status !== 'rejected'}
            <form class="up-member-form" onsubmit={addMember}>
              <input type="text" bind:value={memberUsername} maxlength="64" dir="ltr"
                     placeholder="نام کاربری عضو جدید" aria-label="نام کاربری عضو جدید" />
              <button class="btn secondary small" type="submit" disabled={memberBusy || !memberUsername.trim()}>
                {memberBusy ? 'داره اضافه می‌کنه…' : 'افزودن عضو'}
              </button>
            </form>
          {/if}
        </div>
      </section>
    {/if}

    {#if me.state === 'none' || me.state === 'rejected'}
      <section class="up-form">
        <h2>{me.state === 'rejected' ? 'ثبت دوبارهٔ گروه' : 'ثبت گروه'}</h2>
        <p class="muted">{me.message}</p>
        <form onsubmit={submitGroup}>
          <div class="field">
            <label for="up-name">نام گروه</label>
            <input id="up-name" bind:value={name} maxlength="80" required placeholder="مثلاً تیم فارسی‌ساز آلفا" />
          </div>
          <div class="field">
            <label for="up-link">لینک گروه (اختیاری)</label>
            <input id="up-link" bind:value={link} maxlength="500" dir="ltr" placeholder="https://t.me/…" />
          </div>
          <div class="field">
            <label for="up-desc">توضیح کوتاه (اختیاری)</label>
            <textarea id="up-desc" bind:value={description} maxlength="500" rows="3"
                      placeholder="چه کاری انجام می‌دهید؟"></textarea>
          </div>
          <div class="row-actions">
            <button class="btn" type="submit" disabled={busy || name.trim().length < 3}>
              {busy ? 'داره ثبت می‌کنه…' : 'فرستادن برای تأیید مدیر'}
            </button>
          </div>
        </form>
      </section>
    {:else if me.state === 'pending'}
      <p class="up-wait">گروه‌ت در انتظار تأیید مدیر است؛ تا تأیید بشه امکان بارگذاری نیست. می‌توانی تا آن موقع عضو اضافه کنی.</p>
    {:else if me.can_upload}
      <section class="up-upload">
        <h2>بارگذاری مطلب تازه</h2>
        <p class="muted">مطلبت با وضعیت «در انتظار بررسی» ثبت می‌شود و بعد از تأیید مدیر روی سایت می‌آید.</p>
        {#key formKey}
          <DownloadForm mode="publish" {sources} canApprove={false} canApproveTags={false} isPro={false}
                        {busy} steps={true} showSubmit={true} formId="upload-form" onsubmit={publish} />
        {/key}
      </section>
    {/if}
  {:else}
    <div class="empty-state" role="alert">
      <p>وضعیت گروه نیامد؛ یه بار دیگه امتحان کن.</p>
      <button class="btn secondary" type="button" onclick={loadState}>تلاش دوباره</button>
    </div>
  {/if}
</div>


<style>
  .upload-head{display:grid;gap:6px;margin-bottom:var(--s4)}
  .upload-head h1{font-family:var(--face-display);font-size:var(--fs-display);margin:0}
  .upload-head p{margin:0;max-width:72ch;line-height:1.9;font-size:var(--fs-meta)}
.ai-rule{display:grid;gap:4px;padding:12px 14px;margin-bottom:var(--s4)}
.ai-rule strong{font-size:var(--fs-meta);color:var(--ink)}
.ai-rule p{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80)}
.ai-rule a{color:var(--accent,var(--ink))}
  .up-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin-bottom:var(--s4)}
  .up-step{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:0;border-radius:0}
  .up-n{flex:none;width:26px;height:26px;display:grid;place-items:center;background:var(--w-08);font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);color:var(--ink)}
  .up-step.active .up-n{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper))}
  .up-copy{display:grid;gap:2px;min-width:0}
  .up-copy strong{font-size:var(--fs-meta);color:var(--ink)}
  .up-copy small{font-size:var(--fs-cap);color:var(--w-56);line-height:1.7}
  .up-group,.up-form,.up-upload{margin:var(--s4) 0;display:grid;gap:10px}
  .up-group-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
  .up-head-actions{display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap}
  .up-page-link{font-size:var(--fs-cap);color:var(--accent,var(--ink));text-decoration:none;border:0;padding:2px 0}
  .up-page-link:hover{color:var(--ink);font-weight:700}
  .up-group-head h2,.up-form h2,.up-upload h2{margin:0;font-family:var(--face-display);font-size:var(--fs-h2)}
  .up-pill{font-size:var(--fs-cap);border:0;padding:1px 8px}
  .up-pill.on{color:var(--accent,var(--ink))}
  .up-desc{margin:0;font-size:var(--fs-meta);line-height:1.9;color:var(--w-72)}
  .up-meta{margin:0;font-size:var(--fs-cap);color:var(--w-56);overflow-wrap:anywhere}
  .up-meta a{color:var(--accent,var(--ink))}
  .up-reject{margin:0;font-size:var(--fs-meta);color:var(--ink);line-height:1.8;border-inline-start:0;padding-inline-start:10px}
  .up-wait{margin:var(--s4) 0;font-size:var(--fs-meta);line-height:1.9;color:var(--w-72)}
  .up-members h3{margin:0 0 6px;font-size:var(--fs-meta);color:var(--w-72);font-family:var(--face-body);font-weight:700}
  .up-members ul{list-style:none;margin:0 0 8px;padding:0;display:grid;gap:4px}
  .up-members li{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:var(--fs-cap);color:var(--w-72)}
  .up-member-form{display:flex;gap:8px;flex-wrap:wrap;max-width:420px}
  .up-member-form input{flex:1;min-width:160px}
  .up-form form{display:grid;gap:10px;max-width:620px}
  .field{display:grid;gap:4px}
  .field label{font-size:var(--fs-cap);color:var(--w-72)}
  .row-actions{display:flex;gap:8px;flex-wrap:wrap}
</style>
