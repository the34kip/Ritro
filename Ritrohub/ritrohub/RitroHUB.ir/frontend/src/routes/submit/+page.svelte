<script lang="ts">
  /**
   * /submit — «ارسال مطلب» (release 29).
   *
   * A signed-in visitor proposes content for the site: kind, title, download link(s)
   * (the same URL rules as listings), source name/url, a short description, optional
   * image links. The row waits in
   * the panel's /admin/submissions queue; when an admin approves it, a draft listing is
   * made from it and +25 XP lands in the account's level ledger.
   */
  import Seo from '$lib/components/Seo.svelte';
  import UploadPanel from '$lib/components/UploadPanel.svelte';
  import { page } from '$app/state';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount, tick } from 'svelte';
  import { api, ApiError } from '$lib/api';
  import { faDate } from '$lib/dates';
  
  const KINDS = [
    { value: 'game', label: 'بازی' },
    { value: 'mod', label: 'مود' },
    { value: 'localization', label: 'فارسی‌ساز' },
    { value: 'tool', label: 'ابزار' }
  ];
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');

  let tab = $derived(page.url.searchParams.get('tab') === 'upload' ? 'upload' : 'intro');
  let loading = $state(true);
  let user = $state<any>(null);
  let error = $state('');
  let notice = $state('');
  let busy = $state(false);
  let sent = $state<{ id: number; message: string } | null>(null);

  let kind = $state('mod');
  let title = $state('');
  let links = $state('');
  let sourceName = $state('');
  let sourceUrl = $state('');
  let description = $state('');
  let images = $state('');
  // Release 108: AI-made content rule — the two checkboxes of the form.
  let aiDeclared = $state(false);
  let aiCodeDeclared = $state(false);
  let file = $state<File | null>(null);
  let fileError = $state('');
  let phase = $state<'idle' | 'scanning' | 'sending'>('idle');
  // Release 50: per-field validation. Errors stay hidden until the first submit attempt,
  // then update live while typing; a server 422 is mapped back to its own field.
  let attempted = $state(false);
  let serverError = $state<{ key: string; message: string }>({ key: '', message: '' });

  type Mine = {
    id: number; title: string; kind_label: string; status: string; status_label: string;
    admin_note: string;
    created_at: string | null; xp_awarded: boolean; listing_url?: string;
    uploads?: { original_name: string; verdict_label: string }[];
    ai_made?: boolean; ai_declared?: boolean; ai_detected?: boolean;
  };
  let mine = $state<Mine[]>([]);
  let xpReward = $state(25);

  const linkLines = $derived(links.split('\n').map((line) => line.trim()).filter(Boolean));
  const imageLines = $derived(images.split('\n').map((line) => line.trim()).filter(Boolean));

  const BANNED_EXTS = ['.exe', '.scr', '.bat', '.cmd', '.msi', '.com', '.pif', '.jar'];
  const FIELD_IDS: Record<string, string> = {
    title: 'sub-title', links: 'sub-links', sourceName: 'sub-source', sourceUrl: 'sub-source-url',
    description: 'sub-desc', images: 'sub-images'
  };
  const FIELD_ORDER = ['title', 'links', 'sourceName', 'sourceUrl', 'description', 'images'];
  // The server's field names (DownloadValidationError.field / pydantic loc) → this form's fields.
  const SERVER_KEYS: Record<string, string> = {
    title: 'title', description: 'description', links: 'links', download_parts: 'links',
    source_name: 'sourceName', source_url: 'sourceUrl', images: 'images'
  };

  /** The same URL rules the server applies, checked before sending. */
  function urlOk(raw: string, mode: 'download' | 'image' | 'source' = 'download'): boolean {
    const value = raw.trim();
    if (!value) return true;
    if (mode === 'image' && (value.startsWith('/assets/') || value.startsWith('/data/')) && !value.includes('..')) return true;
    if (/\s/.test(value)) return false;
    let text = value;
    if (!/^[a-z][a-z0-9+.-]*:/i.test(text) && !text.startsWith('//')) {
      const head = text.split('/')[0];
      if (head.includes('.') && !head.startsWith('.')) text = 'https://' + text;
      else return false;
    }
    if (!/^https?:\/\//i.test(text)) return false;
    let url: URL;
    try { url = new URL(text); } catch { return false; }
    if (!url.hostname || !url.hostname.includes('.') || url.username || url.password) return false;
    if (mode === 'download') {
      const path = url.pathname.toLowerCase();
      if ((!url.pathname || url.pathname === '/') && !url.search) return false;
      if (BANNED_EXTS.some((ext) => path.endsWith(ext))) return false;
    }
    return true;
  }

  const clientErrors = $derived.by<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    const t = title.trim();
    if (!t) out.title = 'این فیلد خالیه';
    else if (t.length < 3) out.title = 'عنوان باید حداقل ۳ حرف باشه';
    if (!linkLines.length && !file) out.links = 'این فیلد خالیه یا یه فایل انتخاب کن';
    else if (linkLines.some((line) => !urlOk(line, 'download'))) out.links = 'لینک درست نیست';
    const sn = sourceName.trim();
    if (!sn) out.sourceName = 'این فیلد خالیه';
    else if (sn.length < 2) out.sourceName = 'نام منبع باید حداقل ۲ حرف باشه';
    if (sourceUrl.trim() && !urlOk(sourceUrl, 'source')) out.sourceUrl = 'لینک درست نیست';
    const d = description.trim();
    if (!d) out.description = 'این فیلد خالیه';
    else if (d.length < 10) out.description = 'توضیح باید حداقل ۱۰ کاراکتر باشه';
    if (imageLines.some((line) => !urlOk(line, 'image'))) out.images = 'لینک درست نیست';
    return out;
  });
  const shownErrors = $derived.by<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    if (attempted) Object.assign(out, clientErrors);
    if (serverError.key) out[serverError.key] = serverError.message;
    return out;
  });

  function clearServer(key: string) {
    if (serverError.key === key) serverError = { key: '', message: '' };
  }

  async function focusFirstInvalid() {
    const key = FIELD_ORDER.find((item) => shownErrors[item]);
    if (!key) return;
    await tick();
    const el = document.getElementById(FIELD_IDS[key] ?? '');
    if (el) {
      el.focus();
      el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  }

  function normalizeServerMessage(fieldName: string, message: string): string {
    const isLinkField = ['links', 'download_parts', 'source_url', 'images'].includes(fieldName);
    if (isLinkField || message.includes('لینک') || message.includes('آدرس')) return 'لینک درست نیست';
    if (message.includes('خالی') || message.includes('وارد کن')) return 'این فیلد خالیه';
    return message;
  }

  const UPLOAD_EXTS = ['zip', 'rar', '7z', 'exe'];

  function onFile(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    fileError = '';
    const chosen = input.files?.[0] ?? null;
    if (!chosen) {
      file = null;
      return;
    }
    const ext = (chosen.name.toLowerCase().split('.').pop() ?? '').trim();
    if (!UPLOAD_EXTS.includes(ext)) {
      fileError = 'فقط فایل zip، rar، 7z یا exe قبول می‌شه';
      input.value = '';
      file = null;
      return;
    }
    file = chosen;
  }

  onMount(async () => {
    try {
      const session = await api<{ user: any }>('/api/auth/me');
      user = session.user;
      await loadMine();
    } catch {
      user = null;
    } finally {
      loading = false;
    }
  });

  async function loadMine() {
    try {
      const result = await api<{ items: Mine[]; xp_reward: number }>('/api/submissions/mine');
      mine = result.items ?? [];
      xpReward = Number(result.xp_reward || 25);
    } catch {
      mine = [];
    }
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    attempted = true;
    serverError = { key: '', message: '' };
    if (Object.keys(clientErrors).length) {
      await focusFirstInvalid();
      return;
    }
    busy = true;
    error = '';
    notice = '';
    fileError = '';
    phase = file ? 'scanning' : 'sending';
    try {
      let uploadId: number | null = null;
      if (file) {
        const form = new FormData();
        form.append('file', file);
        try {
          const uploaded = await api<{ upload_id: number }>('/api/uploads', {
            method: 'POST',
            body: form
          });
          uploadId = uploaded.upload_id;
        } catch (cause) {
          fileError = cause instanceof Error ? cause.message : 'فایل بررسی نشد؛ یه بار دیگه بزن';
          return;
        }
        phase = 'sending';
      }
      const result = await api<{ ok: boolean; id: number; message: string }>('/api/submissions', {
        method: 'POST',
        body: JSON.stringify({
          kind,
          title: title.trim(),
          description: description.trim(),
          links: linkLines,
          source_name: sourceName.trim(),
          source_url: sourceUrl.trim(),
          images: imageLines,
          upload_id: uploadId,
          ai_declared: aiDeclared,
          ai_code_declared: aiCodeDeclared
        })
      });
      sent = { id: result.id, message: result.message };
      notice = result.message;
      title = '';
      links = '';
      sourceName = '';
      sourceUrl = '';
      description = '';
      images = '';
      aiDeclared = false;
      aiCodeDeclared = false;
      file = null;
      fileError = '';
      const input = document.getElementById('sub-file') as HTMLInputElement | null;
      if (input) input.value = '';
      await loadMine();
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'فرستاده نشد؛ یه بار دیگه بزن';
      const serverField = cause instanceof ApiError ? cause.field : '';
      const key = SERVER_KEYS[serverField] ?? '';
      if (key) {
        serverError = { key, message: normalizeServerMessage(serverField, message) };
        await focusFirstInvalid();
      } else {
        error = message;
      }
    } finally {
      busy = false;
      phase = 'idle';
    }
  }

  function again() {
    sent = null;
    attempted = false;
    fileError = '';
    serverError = { key: '', message: '' };
  }
</script>

<Seo
  title="ارسال مطلب | ریتروهاب"
  description="یه بازی، مود، فارسی‌ساز یا ابزار داری؟ بفرستش تا بررسی بشه و با تأییدش امتیاز لول بگیری."
  path="/submit"
  robots={ROBOTS_PRIVATE}
/>

<section class="page-wrap submit-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / SUBMIT</span>
    <h1>ارسال مطلب</h1>
    <p class="lead">
      یه بازی، مود، فارسی‌ساز یا ابزار پیدا کردی که تو سایت نیست؟ مشخصاتش رو این‌جا بنویس تا بررسی بشه. هر مطلبی که تأیید بشه، <strong>{fa(xpReward)} امتیاز</strong> به لولت اضافه می‌کنه.
    </p>
  </header>

  <div class="simple-card ai-rule" role="note">
    <strong>قانون هوش مصنوعی</strong>
    <p>بازیها و پروژههایی که کدشان با کمک هوش مصنوعی نوشته شده اشکالی ندارند، ولی مدلها، رابط کاربری (UI) و تصاویر نباید با هوش مصنوعی ساخته شده باشند.</p>
    <p class="small muted">مطلبهای ساختهشده با هوش مصنوعی با نشان «ساخته شده با هوش مصنوعی» در گوشه صفحه نمایش داده میشوند و مدیر درباره انتشارشان تصمیم میگیرد. <a href="/rules#ai">قوانین کامل</a> · <a href="/guides/ai-content-rules">راهنمای بیشتر</a></p>
  </div>

  <nav class="submit-tabs" aria-label="نوع ارسال">
    <a class="chip" class:active={tab !== 'upload'} href="/submit">معرفی مطلب</a>
    <a class="chip" class:active={tab === 'upload'} href="/submit?tab=upload">بارگذاری فایل</a>
  </nav>

  {#if tab === 'upload'}
    <UploadPanel />
  {:else}
{#if loading}
    <div class="empty-state">داره حساب رو چک می‌کنه…</div>
  {:else if !user}
    <div class="simple-card signin-card">
      <h2>برای ارسال مطلب باید وارد حسابت بشی</h2>
      <p class="muted">با GitHub یا Steam وارد شو؛ بعد همین صفحه باز می‌مونه و فرمش میاد.</p>
      <a class="btn" href="/auth">ورود به حساب</a>
    </div>
  {:else}
    {#if sent}
      <div class="simple-card sent" role="status">
        <h2>ثبت شد</h2>
        <p class="muted">{sent.message}</p>
        <p class="muted small">توی پنل بررسی می‌شه؛ هر وقت تأیید یا رد شد، وضعیتش همین پایین صفحه دیده می‌شه</p>
        <div class="sent-actions">
          <button class="btn secondary" type="button" onclick={again}>یکی دیگه بفرست</button>
          <a class="btn secondary" href="/account">حساب من</a>
        </div>
      </div>
    {/if}

    <form class="simple-card submit-form" onsubmit={submit}>
      <div class="field">
        <span class="label">چی هست؟</span>
        <div class="chips" role="radiogroup" aria-label="نوع مطلب">
          {#each KINDS as row (row.value)}
            <button class="chip" class:active={kind === row.value} type="button"
                    role="radio" aria-checked={kind === row.value} onclick={() => (kind = row.value)}>
              {row.label}
            </button>
          {/each}
        </div>
      </div>

      <div class="field" class:has-error={Boolean(shownErrors.title)}>
        <label for="sub-title">عنوان</label>
        <input id="sub-title" bind:value={title} maxlength="120" autocomplete="off"
               class:invalid={Boolean(shownErrors.title)}
               aria-invalid={Boolean(shownErrors.title)}
               aria-describedby={shownErrors.title ? 'sub-title-err' : undefined}
               oninput={() => clearServer('title')}
               placeholder="مثلاً Hollow Knight — فارسی‌ساز" />
        {#if shownErrors.title}
          <p id="sub-title-err" class="field-error" role="alert">{shownErrors.title}</p>
        {:else}
          <span class="hint">حداقل ۳ حرف؛ همون اسمی که می‌خوای روی سایت بیاد</span>
        {/if}
      </div>

      <div class="field" class:has-error={Boolean(shownErrors.links)}>
        <label for="sub-links">لینک‌های دانلود</label>
        <textarea id="sub-links" bind:value={links} rows="4" dir="ltr"
                  class:invalid={Boolean(shownErrors.links)}
                  aria-invalid={Boolean(shownErrors.links)}
                  aria-describedby={shownErrors.links ? 'sub-links-err' : undefined}
                  oninput={() => clearServer('links')}
                  placeholder="https://…&#10;https://…"></textarea>
        {#if shownErrors.links}
          <p id="sub-links-err" class="field-error" role="alert">{shownErrors.links}</p>
        {:else}
          <span class="hint">هر خط یک لینک. آدرس صفحهٔ دانلود یا پارت‌های شماره‌دار؛ لینک مستقیم فایل اجرایی قبول نیست. اگه فایل رو مستقیم می‌فرستی، این کادر لازم نیست</span>
        {/if}
      </div>

      <div class="field" class:has-error={Boolean(fileError)}>
        <label for="sub-file">یا فایل رو مستقیم بفرست (اختیاری)</label>
        <input id="sub-file" type="file" accept=".zip,.rar,.7z,.exe" onchange={onFile}
               class:invalid={Boolean(fileError)} aria-invalid={Boolean(fileError)} />
        {#if fileError}
          <p class="field-error" role="alert">{fileError}</p>
        {:else if file}
          <span class="hint">{file.name} · {fa(Math.max(1, Math.round(file.size / (1024 * 1024))))} مگابایت؛ قبل از انتشار خودکار اسکن امنیتی می‌شه</span>
        {:else}
          <span class="hint">فقط zip، rar، 7z یا exe؛ قبل از انتشار خودکار اسکن امنیتی می‌شه و فایل مشکوک یا آلوده قبول نمی‌شه</span>
        {/if}
      </div>

      <div class="split">
        <div class="field" class:has-error={Boolean(shownErrors.sourceName)}>
          <label for="sub-source">اسم منبع</label>
          <input id="sub-source" bind:value={sourceName} maxlength="120" autocomplete="off"
                 class:invalid={Boolean(shownErrors.sourceName)}
                 aria-invalid={Boolean(shownErrors.sourceName)}
                 aria-describedby={shownErrors.sourceName ? 'sub-source-err' : undefined}
                 oninput={() => clearServer('sourceName')}
                 placeholder="مثلاً P30Day یا کانال خودت" />
          {#if shownErrors.sourceName}
            <p id="sub-source-err" class="field-error" role="alert">{shownErrors.sourceName}</p>
          {/if}
        </div>
        <div class="field" class:has-error={Boolean(shownErrors.sourceUrl)}>
          <label for="sub-source-url">آدرس منبع</label>
          <input id="sub-source-url" bind:value={sourceUrl} maxlength="1024" dir="ltr" autocomplete="off"
                 class:invalid={Boolean(shownErrors.sourceUrl)}
                 aria-invalid={Boolean(shownErrors.sourceUrl)}
                 aria-describedby={shownErrors.sourceUrl ? 'sub-source-url-err' : undefined}
                 oninput={() => clearServer('sourceUrl')}
                 placeholder="https://… (اختیاری)" />
          {#if shownErrors.sourceUrl}
            <p id="sub-source-url-err" class="field-error" role="alert">{shownErrors.sourceUrl}</p>
          {/if}
        </div>
      </div>

      <div class="field" class:has-error={Boolean(shownErrors.description)}>
        <label for="sub-desc">توضیح</label>
        <textarea id="sub-desc" bind:value={description} rows="6" maxlength="4000"
                  class:invalid={Boolean(shownErrors.description)}
                  aria-invalid={Boolean(shownErrors.description)}
                  aria-describedby={shownErrors.description ? 'sub-desc-err' : undefined}
                  oninput={() => clearServer('description')}
                  placeholder="این چیه، برای چه نسخه‌ای هست، چی داره و هر چیزی که باید بدونیم"></textarea>
        {#if shownErrors.description}
          <p id="sub-desc-err" class="field-error" role="alert">{shownErrors.description}</p>
        {:else}
          <span class="hint">حداقل ۱۰ کاراکتر</span>
        {/if}
      </div>

      <div class="field" class:has-error={Boolean(shownErrors.images)}>
        <label for="sub-images">لینک تصویر (اختیاری)</label>
        <textarea id="sub-images" bind:value={images} rows="3" dir="ltr"
                  class:invalid={Boolean(shownErrors.images)}
                  aria-invalid={Boolean(shownErrors.images)}
                  aria-describedby={shownErrors.images ? 'sub-images-err' : undefined}
                  oninput={() => clearServer('images')}
                  placeholder="https://…&#10;https://…"></textarea>
        {#if shownErrors.images}
          <p id="sub-images-err" class="field-error" role="alert">{shownErrors.images}</p>
        {:else}
          <span class="hint">هر خط یک تصویر؛ اولین تصویر کاور می‌شه</span>
        {/if}
      </div>

      <fieldset class="ai-check">
        <legend>هوش مصنوعی</legend>
        <label class="ai-check-row">
          <input type="checkbox" bind:checked={aiDeclared} />
          <span>تصاویر/UI این پروژه با هوش مصنوعی ساخته شده</span>
        </label>
        <label class="ai-check-row">
          <input type="checkbox" bind:checked={aiCodeDeclared} />
          <span>کد این پروژه با هوش مصنوعی نوشته شده (اشکالی ندارد؛ فقط برای اطلاع مدیر)</span>
        </label>
        <p class="hint">اگر این تیکها خالی باشند، بررسی خودکار تصاویر هم انجام میشود و اگر نشانهای از ساخت با هوش مصنوعی پیدا شود، مطلب علامت میخورد و مدیر بررسی میکند.</p>
      </fieldset>

      {#if error}<p class="error" role="alert">{error}</p>{/if}

      <div class="send-row">
        <button class="btn submit-send" type="submit" disabled={busy}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/submit.png" width="17" height="17" alt="" aria-hidden="true" style="image-rendering:pixelated" />
          {phase === 'scanning' ? 'داره فایل رو اسکن می‌کنه…' : busy ? 'داره می‌ره…' : 'بفرست'}
        </button>
      </div>
    </form>

    <div class="mine">
      <h2><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/upload.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" /> ارسال‌های من</h2>
      {#if mine.length}
        <ul class="mine-list">
          {#each mine as row (row.id)}
            <li>
              <div class="mine-main">
                <strong>{row.title}</strong>
                {#if row.ai_made}<span class="ai-flag">ساخته شده با هوش مصنوعی</span>{/if}
                <span class="mine-meta">
                  {row.kind_label}
                  {#if row.created_at} · {faDate(row.created_at)}{/if}
                </span>
                {#each row.uploads ?? [] as upload, uploadIndex (uploadIndex)}
                  <span class="mine-meta">فایل پیوست: {upload.original_name} ({upload.verdict_label})</span>
                {/each}
                {#if row.admin_note}<span class="mine-note">یادداشت بررسی: {row.admin_note}</span>{/if}
              </div>
              <div class="mine-side">
                <span class="state-pill" class:on={row.status === 'pending'} class:ok={row.status === 'approved'} class:bad={row.status === 'rejected'}>
                  {row.status_label}
                </span>
                {#if row.xp_awarded}<span class="xp-tag">+{fa(xpReward)} امتیاز</span>{/if}
                {#if row.listing_url && row.status === 'approved'}
                  <a class="link-btn" href={row.listing_url} target="_blank" rel="noopener">دیدن پیش‌نویس</a>
                {/if}
              </div>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted small">هنوز چیزی نفرستادی؛ اولین مطلبت رو از فرم بالا بفرست</p>
      {/if}
    </div>
  {/if}
  {/if}
</section>

<style>
.submit-page{display:grid;gap:var(--s4);padding-bottom:60px}
.submit-page h1{font-family:var(--face-display);font-size:var(--fs-display);margin:var(--s2) 0 var(--s3)}
.submit-title{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.submit-ico{width:34px;height:34px;flex:none}
.submit-send{display:inline-flex;align-items:center;gap:7px}
.ai-rule{display:grid;gap:4px;padding:12px 14px}
.ai-rule strong{font-size:var(--fs-meta);color:var(--ink)}
.ai-rule p{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80)}
.ai-rule a{color:var(--accent,var(--ink))}
.ai-check{border:0;border-radius:0;margin:0 0 var(--s4);padding:0;display:grid;gap:6px}
.ai-check legend{font-size:var(--fs-meta);color:var(--ink);font-weight:700;margin-bottom:4px}
.ai-check-row{display:flex;align-items:flex-start;gap:8px;font-size:var(--fs-meta);color:var(--w-80);line-height:1.8}
.ai-check-row input{margin-top:4px}
.ai-flag{display:inline-flex;align-items:center;background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);padding:1px 6px}
.submit-form .field>.field-error{margin:2px 0 0;font-size:var(--fs-cap);font-weight:700;color:var(--ink);line-height:1.8}
.intro{font-size:var(--fs-meta);line-height:var(--lh-body);max-width:62ch;margin:0 0 var(--s4)}
.submit-form{margin-top:var(--s3)}
.submit-form .field{margin-bottom:var(--s4)}
.submit-form .field.has-error>label,.submit-form .field.has-error>span.label{color:var(--ink)}
.submit-form .field>label{display:block;margin-bottom:2px}
.split{display:grid;grid-template-columns:1fr 1fr;gap:var(--s3)}
.chips{display:flex;flex-wrap:wrap;gap:var(--s1)}
.hint{font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
.send-row{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}
.submit-form input[type="file"]{max-width:100%;font-size:var(--fs-meta);color:var(--w-72)}
.send-row .btn{display:inline-flex;align-items:center;gap:7px}
.signin-card{max-width:520px}
.sent{margin-bottom:var(--s3)}
.sent h2{font-size:var(--fs-h2);margin:0 0 var(--s2)}
.sent p{margin:0 0 var(--s1)}
.sent-actions{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}
.mine{margin-top:var(--s5);padding-top:var(--s4);border-top:0}
.mine h2{display:flex;align-items:center;gap:8px;font-size:var(--fs-h3);margin:0 0 var(--s3)}
.mine-list{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.mine-list li{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
  border:0;border-radius:0;padding:12px 14px;background:var(--surface-3)}
.mine-main{display:grid;gap:3px;min-width:0}
.mine-main strong{font-size:var(--fs-meta);overflow-wrap:anywhere}
.mine-meta,.mine-note{font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
.mine-side{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.state-pill{border:0;border-radius:0;padding:3px 9px;font-size:var(--fs-cap);color:var(--w-72)}
.state-pill.on{color:var(--ink)}
.state-pill.ok{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-weight:700}
.state-pill.bad{color:var(--w-38)}
.xp-tag{font-size:var(--fs-cap);color:var(--ink);border:0;border-radius:0;padding:3px 8px}
.link-btn{font-size:var(--fs-cap);color:var(--ink);border-bottom:0}
@media (hover:none) and (pointer:coarse){
  .submit-page{display:grid;gap:var(--s4);padding-bottom:110px}
  .split{grid-template-columns:1fr}
  .submit-form{padding:14px;border-radius:0}
  .submit-form input,.submit-form textarea,.submit-form select{font-size:var(--fs-h3);min-height:44px}
  .send-row .btn{width:100%;min-height:46px;justify-content:center}
  .mine-list li{border-radius:0;padding:14px}
}
@media (hover:none) and (pointer:coarse){
  /* release33: the «my submissions» rows keep the reference card. */
  .mine-list li{border:0 ;border-radius:0 ;background-color:var(--surface-2);padding:14px }
  .mine-main strong{font-size:var(--fs-h3);font-weight:800}
  .mine-note{color:var(--w-56)}
  .state-pill{border:0 ;background:var(--surface-2);color:var(--w-72);border-radius:0 ;font-weight:800}
  .state-pill.on{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper))}
  .state-pill.ok{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper))}
  .xp-tag{border:0 ;background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));border-radius:0 ;font-weight:800}
  .submit-form .field>label,.submit-form .field>span.label{font-size:var(--fs-meta);color:var(--w-72)}
}
</style>
