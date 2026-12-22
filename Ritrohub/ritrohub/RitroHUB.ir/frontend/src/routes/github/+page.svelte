<script lang="ts">
  /**
   * /github — user-submitted GitHub projects (release 108).
   *
   * Approved projects are square cards in the site's own look: repo name, description,
   * stars, language, topics and a link to the repo or its Releases page. Nothing from the
   * repository is copied onto this server. Signed-in visitors can submit one repo address
   * from the form below; it waits in the panel at /admin/github-projects.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { breadcrumbLd } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api, ApiError } from '$lib/api';
  import { faDate } from '$lib/dates';

  type Project = {
    id: number; owner_login: string; repo_name: string; full_name: string; url: string;
    description: string; stars: number; language: string;
    last_release_tag: string; last_release_url: string; releases_url: string;
    topics: string[]; created_at: string | null;
  };

  let projects = $state<Project[]>([]);
  let loading = $state(true);
  let listError = $state('');
  let user = $state<any>(null);

  let url = $state('');
  let description = $state('');
  let busy = $state(false);
  let formError = $state('');
  let fieldError = $state('');
  let notice = $state('');

  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  const TITLE = 'پروژه‌های گیت‌هاب | ریتروهاب';
  const DESC = 'پروژه‌های گیت‌هابی که کاربرای ریتروهاب ساختن یا معرفی کردن: ابزارها، ربات‌ها، فارسی‌سازها و پروژه‌های متن‌باز. هر پروژه با ستاره، زبان و آخرین نسخه‌اش.';

  onMount(async () => {
    loadProjects();
    try {
      const session = await api<{ user: any }>('/api/auth/me');
      user = session.user ?? null;
    } catch {
      user = null;
    }
  });

  async function loadProjects() {
    loading = true;
    listError = '';
    try {
      const result = await api<{ items: Project[]; total: number }>('/api/github-projects');
      projects = result.items ?? [];
    } catch (cause) {
      listError = cause instanceof Error ? cause.message : 'فهرست پروژه‌ها نیومد؛ یه بار دیگه امتحان کن';
    } finally {
      loading = false;
    }
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    formError = '';
    fieldError = '';
    notice = '';
    const raw = url.trim();
    if (!raw) {
      fieldError = 'لینک پروژهٔ گیت‌هاب رو وارد کن';
      return;
    }
    busy = true;
    try {
      const result = await api<{ id: number; message: string }>('/api/github-projects', {
        method: 'POST',
        body: JSON.stringify({ url: raw, description: description.trim() })
      });
      notice = result.message || 'پروژه ثبت شد و رفت برای بررسی.';
      url = '';
      description = '';
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'فرستاده نشد؛ یه بار دیگه بزن';
      const field = cause instanceof ApiError ? cause.field : '';
      if (field === 'url' || message.includes('github') || message.includes('لینک') || message.includes('ریپو')) {
        fieldError = message;
      } else {
        formError = message;
      }
    } finally {
      busy = false;
    }
  }
</script>

<Seo
  title={TITLE}
  description={DESC}
  path="/github"
  jsonld={breadcrumbLd([{ name: 'پروژه‌های گیت‌هاب', path: '/github' }])}
/>

<section class="page-wrap github-page">
  <header class="page-head">
    <span class="eyebrow">RITRO / GITHUB</span>
    <h1>پروژه‌های گیت‌هاب</h1>
    <p class="lead">
      پروژه‌های متن‌باز کاربرای ریتروهاب: ابزار، ربات، فارسی‌ساز و هر چیزی که به ریترو مربوطه. هر کارت به خود ریپو و صفحهٔ Releases لینک می‌ده؛ هیچ فایلی از ریپو روی سرور سایت نگه داشته نمی‌شه.
    </p>
  </header>

  <section class="gh-submit" id="submit">
    <h2>پروژه داری؟ بفرستش</h2>
    {#if !user}
      <p class="muted">برای ثبت پروژه باید وارد حسابت بشی.</p>
      <a class="btn" href="/auth">ورود به حساب</a>
    {:else}
      <form class="gh-form" onsubmit={submit}>
        <div class="field" class:has-error={Boolean(fieldError)}>
          <label for="gh-url">لینک ریپو در گیت‌هاب</label>
          <input id="gh-url" bind:value={url} dir="ltr" maxlength="512" autocomplete="off"
                 class:invalid={Boolean(fieldError)}
                 aria-invalid={Boolean(fieldError)}
                 oninput={() => (fieldError = '')}
                 placeholder="https://github.com/owner/repo" />
          {#if fieldError}
            <p class="field-error" role="alert">{fieldError}</p>
          {:else}
            <span class="hint">فقط آدرس github.com؛ ریپوهای عمومی بدون توکن هم بررسی می‌شن</span>
          {/if}
        </div>
        <div class="field">
          <label for="gh-desc">توضیح کوتاه (اختیاری)</label>
          <textarea id="gh-desc" bind:value={description} rows="3" maxlength="500"
                    placeholder="این پروژه چیه و چه ربطی به ریترو داره؟"></textarea>
        </div>
        {#if formError}<p class="error" role="alert">{formError}</p>{/if}
        {#if notice}<p class="success" role="status">{notice}</p>{/if}
        <div class="send-row">
          <button class="btn" type="submit" disabled={busy}>
            {busy ? 'داره می‌فرسته…' : 'فرستادن برای بررسی'}
          </button>
        </div>
      </form>
    {/if}
  </section>

  {#if loading}
    <div class="empty-state">پروژه‌ها دارن میاد…</div>
  {:else if listError}
    <div class="empty-state">
      <p>{listError}</p>
      <button class="btn secondary small" type="button" onclick={loadProjects}>تلاش دوباره</button>
    </div>
  {:else if !projects.length}
    <div class="empty-state">
      <p>هنوز پروژه‌ای تأیید نشده. اولین پروژه رو تو فرم بالا بفرست تا بعد از بررسی همین‌جا بیاد.</p>
    </div>
  {:else}
    <div class="gh-grid">
      {#each projects as project (project.id)}
        <article class="gh-card">
          <header class="gh-card-head">
            <a class="gh-name" href={project.url} target="_blank" rel="noopener noreferrer" dir="ltr">
              {project.full_name}
            </a>
            <span class="gh-stars" title="ستاره‌های گیت‌هاب">
              <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/star.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />
              {fa(project.stars)}
            </span>
          </header>
          <p class="gh-desc">{project.description || 'توضیحی برای این ریپو ثبت نشده.'}</p>
          <div class="gh-meta">
            {#if project.language}
              <span class="gh-chip" dir="ltr">{project.language}</span>
            {/if}
            {#if project.last_release_tag}
              <span class="gh-chip" dir="ltr">{project.last_release_tag}</span>
            {/if}
            {#if project.created_at}
              <span class="gh-date">{faDate(project.created_at)}</span>
            {/if}
          </div>
          {#if project.topics.length}
            <ul class="gh-topics">
              {#each project.topics.slice(0, 4) as topic (topic)}
                <li dir="ltr">#{topic}</li>
              {/each}
            </ul>
          {/if}
          <footer class="gh-links">
            <a class="link-btn" href={project.url} target="_blank" rel="noopener noreferrer">دیدن ریپو</a>
            <a class="link-btn" href={project.last_release_url || project.releases_url} target="_blank" rel="noopener noreferrer">Releases</a>
          </footer>
        </article>
      {/each}
    </div>
  {/if}
</section>

<style>
  .github-page{display:grid;gap:var(--s4);padding-bottom:60px}
  .github-page h1{font-family:var(--face-display);font-size:var(--fs-display);margin:var(--s2) 0 var(--s3)}
  .gh-submit{background:var(--surface-2);padding:var(--s4);display:grid;gap:var(--s3)}
  .gh-submit h2{font-family:var(--face-display);font-size:var(--fs-h3);margin:0}
  .gh-form{display:grid;gap:var(--s3);max-width:640px}
  .gh-form .field{display:grid;gap:4px}
  .gh-form .field-error{margin:0;font-size:var(--fs-cap);font-weight:700;color:var(--ink)}
  .hint{font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
  .send-row{display:flex;justify-content:flex-start}
  .gh-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--s3)}
  .gh-card{display:flex;flex-direction:column;gap:10px;min-width:0;padding:var(--s3);background:var(--surface-2)}
  .gh-card:hover{background:var(--surface-3)}
  .gh-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:8px}
  .gh-name{font-family:var(--face-display);font-weight:800;font-size:var(--fs-meta);color:var(--ink);overflow-wrap:anywhere;line-height:1.5}
  .gh-name:hover,.gh-name:focus-visible{color:var(--accent)}
  .gh-stars{flex:none;display:inline-flex;align-items:center;gap:4px;font-size:var(--fs-cap);color:var(--w-72);font-variant-numeric:tabular-nums}
  .gh-desc{margin:0;font-size:var(--fs-cap);line-height:1.9;color:var(--w-72);overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
  .gh-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:auto}
  .gh-chip{font-size:11px;line-height:1.4;padding:2px 6px;background:var(--paper);color:var(--w-72)}
  .gh-date{font-size:11px;color:var(--w-38)}
  .gh-topics{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:4px}
  .gh-topics li{font-size:11px;color:var(--w-56)}
  .gh-links{display:flex;gap:12px;flex-wrap:wrap}
  .gh-links .link-btn{font-size:var(--fs-cap);color:var(--ink);border-bottom:0}
  @media (max-width:1100px){.gh-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
  @media (max-width:760px){.gh-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
  @media (max-width:480px){.gh-grid{grid-template-columns:1fr}}
</style>
