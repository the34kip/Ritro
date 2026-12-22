<script lang="ts">
  /**
   * /admin/publish — the guided publishing screen.
   *
   * One page, five numbered steps (مطلب و منبع، نسخه‌ها و پلتفرم‌ها، لینک‌های دانلود،
   * برچسب‌ها، انتشار) and a summary stuck beside them. The summary counts what the form
   * already holds, and its one primary button stays disabled — with the reason written under
   * it — until the same things the server asks for are there: a title, at least one source,
   * at least one download link. Saving as a draft (the panel's «در انتظار بررسی») is always
   * possible, because a half-written listing is still worth keeping.
   *
   * The two buttons sit outside the <form> and reach it with form="publish-form"; their
   * value is the intent, so «پیش‌نویس» queues the listing whatever the status select says.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api, ApiError, type SourceSite } from '$lib/api';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';
  import DownloadForm from '$lib/components/DownloadForm.svelte';
  import type { PatchDraft } from '$lib/patches';

  type Account = { username: string; display_name?: string; role: string; is_trusted?: boolean };
  type Draft = { title: string; kindLabel: string; sources: number; editions: number; parts: number; tags: number };

  let me = $state<Account | null>(null);
  let sources = $state<SourceSite[]>([]);
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busy = $state(false);
  let created = $state<any>(null);
  let formKey = $state(0);
  let draft = $state<Draft>({ title: '', kindLabel: 'مود', sources: 0, editions: 0, parts: 0, tags: 0 });

  const staff = $derived(['owner', 'admin', 'content_admin'].includes(me?.role ?? ''));
  const allowed = $derived(Boolean(me) && (staff || Boolean(me?.is_trusted)));

  // The same three checks the server makes for a direct publish, in the order a person fixes
  // them: the title, then where the file comes from, then the file's own link.
  const blocked = $derived.by(() => {
    if (draft.title.trim().length < 3) return 'عنوان رو بنویس؛ حداقل ۳ حرف';
    if (draft.sources < 1) return 'برای انتشار حداقل یک سایت منبع لازمه';
    if (draft.parts < 1) return 'برای انتشار حداقل یک لینک دانلود لازمه';
    return '';
  });
  const canPublish = $derived(blocked === '');
  const canDraft = $derived(draft.title.trim().length >= 3);

  // `n` is what the eye reads, `id` is what the form's section carries (pub-step-1 …).
  const steps = [
    { id: '1', n: '۱', label: 'مطلب و منبع' },
    { id: '2', n: '۲', label: 'نسخه‌ها و پلتفرم‌ها' },
    { id: '3', n: '۳', label: 'لینک‌های دانلود' },
    { id: '4', n: '۴', label: 'برچسب‌ها' },
    { id: '5', n: '۵', label: 'انتشار' }
  ];

  onMount(async () => {
    loadPanel();
    try {
      const session = await api<{ user: Account }>('/api/auth/me');
      me = session.user;
    } catch {
      error = 'برای انتشار محتوا باید وارد بشی';
    } finally {
      loading = false;
    }
    if (!error) await loadSources();
  });

  async function loadSources() {
    try {
      const result = await api<{ items: SourceSite[] }>('/api/admin/sources?per_page=100');
      sources = (result.items ?? []).filter((source) => source.is_active !== false);
    } catch {
      try {
        const result = await api<{ items: SourceSite[] }>('/api/sources');
        sources = result.items ?? [];
      } catch { sources = []; }
    }
  }

  /** Write the repeater's entries onto the listing that was just created, one by one. */
  async function writePatches(listingId: number, patches: PatchDraft[]): Promise<number> {
    let written = 0;
    for (const row of patches) {
      if (!row.title?.trim()) continue;
      await api(`/api/admin/downloads/${listingId}/patches`, {
        method: 'POST',
        body: JSON.stringify({
          version: (row.version ?? '').trim(),
          title: row.title.trim(),
          body: row.body ?? '',
          released_at: row.released_at ? row.released_at : null
        })
      });
      written += 1;
    }
    return written;
  }

  /** The form reports its own state; the summary draws it and counts it. */
  function onDraft(state: Record<string, any>) {
    draft = state as Draft;
  }

  async function publish(payload: any) {
    if (busy) return;
    const { patches = [], ...fields } = payload;
    busy = true; error = ''; notice = '';
    try {
      const result = await api<{ listing: any; message: string }>('/api/downloads/publish', {
        method: 'POST', body: JSON.stringify(fields)
      });
      created = result.listing;
      let extra = '';
      try {
        const written = await writePatches(result.listing.id, patches);
        if (written) extra = ` ${fa(written)} تغییر هم ثبت شد`;
      } catch {
        // The listing is published; only its notes failed, and that is said plainly.
        extra = 'ولی اخبار و تغییرات ثبت نشد؛ از «مطلب‌ها» یه بار دیگه امتحان کن';
      }
      notice = `${result.message}${extra}`;
      formKey += 1;
      loadPanel(true);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'مطلب ثبت نشد؛ یه بار دیگه بزن';
      const field = cause instanceof ApiError ? cause.field : '';
      if (!field) error = message;
      return { error: message, field };
    } finally {
      busy = false;
    }
  }
</script>

<Seo
  title="انتشار محتوا | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/publish"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="publish" title="انتشار مطلب" description="پنج قدم، یک صفحه. هر چی لازمه بنویس؛ جمع‌بندی کنار صفحه می‌گه چی کمه.">
  {#if loading}
    <div class="empty-state">داره دسترسی رو چک می‌کنه…</div>
  {:else if !allowed}
    <div class="empty-state" role="alert">
      این بخش برای مدیر‌ها و کاربر‌های ویژه‌ست.
      اگه باید دسترسی داشته باشی، از مالک بخواه حسابت رو «کاربر ویژه» کنه.
      <a class="btn" href="/auth">ورود</a>
    </div>
  {:else}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if notice}<p class="success" role="status">{notice}</p>{/if}

    {#if created}
      <div class="created">
        <div>
          <strong>{created.title}</strong>
          <p class="row-sub">
            وضعیت: {created.status === 'approved' ? 'منتشرشده' : 'در انتظار بررسی'} · {created.kind_label} · <bdi dir="auto">{created.source_site_name || 'بی‌منبع'}</bdi>
          </p>
        </div>
        <div class="row-actions">
          {#if created.status === 'approved'}
            <a class="btn" href={created.url || `/downloads/${created.slug}`} target="_blank" rel="noopener">دیدن صفحه</a>
          {:else}
            <a class="btn" href="/admin/downloads">صف بررسی</a>
          {/if}
          <button class="btn secondary" type="button" onclick={() => { created = null; notice = ''; }}>مطلب بعدی</button>
        </div>
      </div>
    {/if}

    <nav class="pub-steps" aria-label="قدم‌های انتشار">
      {#each steps as step (step.id)}
        <a href={`#pub-step-${step.id}`}><span class="n">{step.n}</span>{step.label}</a>
      {/each}
    </nav>

    <div class="pub-layout">
      {#key formKey}
        <DownloadForm mode="publish" {sources} canApprove={staff} isPro={Boolean(panel.data?.is_pro)}
                      canApproveTags={staff || Boolean(me?.is_trusted)} {busy}
                      steps={true} showSubmit={false} formId="publish-form"
                      onstate={onDraft} onsubmit={publish} />
      {/key}

      <aside class="pub-aside" aria-label="جمع‌بندی مطلب">
        <div class="summary">
          <h2>جمع‌بندی</h2>
          <dl>
            <div><dt>عنوان</dt><dd>{draft.title || '—'}</dd></div>
            <div><dt>نوع</dt><dd>{draft.kindLabel}</dd></div>
            <div><dt>منبع</dt><dd>{fa(draft.sources)}</dd></div>
            <div><dt>نسخه و DLC</dt><dd>{fa(draft.editions)}</dd></div>
            <div><dt>لینک دانلود</dt><dd>{fa(draft.parts)}</dd></div>
            <div><dt>برچسب</dt><dd>{fa(draft.tags)}</dd></div>
          </dl>

          <button class="btn block" type="submit" form="publish-form" value="publish"
                  disabled={busy}>
            {busy ? 'داره ثبت می‌شه…' : 'انتشار'}
          </button>
          {#if busy}<p class="reason">داره چک می‌کنه و ثبت می‌کنه…</p>
          {:else if !canPublish}<p class="reason">{blocked}</p>
          {:else}<p class="reason">همهٔ شرط‌ها هست؛ با این دکمه روی سایت می‌آد</p>{/if}

          <button class="btn secondary block" type="submit" form="publish-form" value="queue"
                  disabled={!canDraft || busy}>ذخیره به‌عنوان پیش‌نویس</button>
          <p class="reason">پیش‌نویس با وضعیت «در انتظار بررسی» ثبت می‌شه و بعد از «مطلب‌ها» تأییدش می‌کنی</p>
        </div>
      </aside>
    </div>
  {/if}
</AdminShell>

<style>
  .created{display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;
    border:0;border-radius:0;padding:var(--s3) var(--s4);margin-bottom:var(--s4)}
  .created strong{font-size:var(--fs-meta)}
  .created .row-sub{margin:2px 0 0}
  .pub-aside{display:grid}
  @media(max-width:900px){.pub-aside{order:-1}}
</style>
