<script lang="ts">
  /**
   * /admin — the panel's front page, rebuilt as a work queue.
   *
   * Three questions, answered on sight:
   *   1. what needs doing now — «کاری که مونده», ordered by what blocks other work,
   *      one action per line;
   *   2. what is waiting — a plain strip of counts, no decoration;
   *   3. where do I write something — the sections, grouped, each with one line of what it
   *      is for.
   * Every number is a column count from /api/admin/overview; nothing here is estimated.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { countOf, fa, groupsFor } from '$lib/admin/nav';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';

  type Task = { key: string; count: number; label: string; action: string; href: string; why: string };

  onMount(() => {
    loadPanel();
  });

  const data = $derived(panel.data);
  const groups = $derived(groupsFor(data?.capabilities).filter((group) => group.key !== 'owner'));
  const ownerGroup = $derived(groupsFor(data?.capabilities).find((group) => group.key === 'owner') ?? null);

  // The order is what blocks the next step first: a listing in the queue holds publishing,
  // a broken link costs a visitor a download, a person waiting for an answer comes last.
  const tasks = $derived.by<Task[]>(() => {
    if (!data) return [];
    const rows: Task[] = [];
    if (data.downloads_pending > 0) {
      rows.push({ key: 'downloads', count: data.downloads_pending, label: 'مطلب منتظر بررسی', action: 'بررسی کن', href: '/admin/downloads', why: 'تا تأیید نشن روی سایت نمیان' });
    }
    if (Number(data.submissions_pending || 0) > 0) {
      rows.push({ key: 'submissions', count: Number(data.submissions_pending || 0), label: 'ارسال کاربر منتظر بررسی', action: 'بررسی کن', href: '/admin/submissions', why: 'با تأییدش پیش نویس مطلب ساخته می شه و ۲۵ امتیاز به فرستنده می رسه' });
    }
    if (Number(data.github_projects_pending || 0) > 0) {
      rows.push({ key: 'github-projects', count: Number(data.github_projects_pending || 0), label: 'پروژهٔ گیت هاب منتظر بررسی', action: 'بررسی کن', href: '/admin/github-projects', why: 'با تأییدش کارتش روی صفحهٔ پروژه های گیت هاب می آد' });
    }
    if (data.reports_open > 0) {
      rows.push({ key: 'reports', count: data.reports_open, label: 'گزارش لینک خراب', action: 'گزارش ها رو ببین', href: '/admin/reports', why: 'یکی داره دنبال فایلی می گرده که باز نمی شه' });
    }
    if (data.feedback_open > 0) {
      rows.push({ key: 'feedback', count: data.feedback_open, label: 'بازخورد تازه', action: 'بازخورد ها رو بخون', href: '/admin/feedback', why: 'از فرم بازخورد اومده و جوابی نگرفته' });
    }
    if (data.tags_pending > 0) {
      rows.push({ key: 'tags', count: data.tags_pending, label: 'برچسب منتظر تأیید', action: 'تأییدشون کن', href: '/admin/tags', why: 'تا تأیید نشن تو فهرست عمومی نمیان' });
    }
    if (data.tickets_open > 0) {
      rows.push({ key: 'support', count: data.tickets_open, label: 'تیکت باز', action: 'پشتیبانی', href: '/admin/support', why: 'کاربر منتظر جوابه' });
    }
    return rows;
  });

  const first = $derived(tasks[0] ?? null);
  const rest = $derived(tasks.slice(1));

  // «نگه دار»: keep one of the quiet comments out of the two-week sweep for good.
  let keepingId = $state<number | null>(null);
  let keepError = $state('');
  async function keepComment(comment: { id: number }) {
    keepingId = comment.id;
    keepError = '';
    try {
      await api(`/api/admin/comments/${comment.id}/keep`, {
        method: 'PATCH', body: JSON.stringify({ kept: true })
      });
      await loadPanel(true);
    } catch (cause) {
      keepError = cause instanceof Error ? cause.message : 'نگه داشتن نظر نشد؛ یه بار دیگه بزن';
    } finally {
      keepingId = null;
    }
  }
</script>

<Seo
  title="پنل مدیریت | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="home" title="پنل" description="اینجا معلومه چی مونده، چی منتظره و از کجا باید بنویسی.">
  {#if !data && !panel.error}
    <div class="empty-state">داره پنل رو باز می کنه…</div>
  {:else if !data && panel.error}
    <div class="empty-state" role="alert">
      {panel.error}
      <a class="btn" href="/auth">دوباره وارد شو</a>
    </div>
  {:else if data}
    <details class="quick-guide">
      <summary>راهنمای سریع: از نصب خالی تا اولین مطلب منتشرشده</summary>
      <ol>
        <li><strong>کلید ها رو بذار</strong> تو فایل <span dir="ltr">.env</span> سرور: آدرس سایت، کلید دیتابیس، شناسهٔ عددی گیت هابِ مالک. بعد سرویس رو بالا بیار</li>
        <li><strong>با حساب مالک وارد شو</strong> نقش مالک از همون شناسهٔ گیت هاب می آد، نه از ایمیل؛ بقیه از پنل «کاربران» نقش می گیرن</li>
        <li><strong>منابع و کلاینت ها رو بساز</strong> تو «منابع» سایت هایی که فایل ازشون می آد، تو تب «کلاینت ها» لوگوی استیم و ویندوز و اندروید و بقیه</li>
        <li><strong>یه مطلب بساز</strong> از «انتشار»: عنوان، منبع، نسخه، لینک دانلود. جمع بندی کنار صفحه می گه چی کمه</li>
        <li><strong>منتشرش کن</strong> اگه با وضعیت «در انتظار بررسی» ثبت شد، تو «مطلب ها» تأییدش کن؛ از اون لحظه روی سایت دیده می شه</li>
      </ol>
    </details>

    <section class="todo" aria-labelledby="todo-head">
      <h2 id="todo-head" class="todo-title">کاری که مونده</h2>
      {#if first}
        <div class="todo-main">
          <div class="lead-line">
            <strong><span class="n">{fa(first.count)}</span> {first.label}</strong>
            <span>{first.why}</span>
          </div>
          <a class="btn" href={first.href}>{first.action}</a>
        </div>
        {#if rest.length}
          <div class="todo-rows">
            {#each rest as task (task.key)}
              <div class="todo-row">
                <span><span class="n">{fa(task.count)}</span> {task.label}</span>
                <a class="link-btn" href={task.href}>{task.action}</a>
              </div>
            {/each}
          </div>
        {/if}
      {:else}
        <div class="todo-done">
          <div class="lead-line">
            <strong>کاری نمونده</strong>
            <span>صف بررسی خالیه و هیچ گزارشی باز نیست</span>
          </div>
          <a class="btn secondary" href="/admin/downloads?status=approved">مطلب های منتشرشده</a>
        </div>
      {/if}
    </section>

    <p class="row-sub gb-line" dir="auto">
      <strong>وضعیت آخرین اجرای گیم بانانا:</strong>
      {#if data.gamebanana_last?.ran_at}
        {faDate(data.gamebanana_last.ran_at, { hour: '2-digit', minute: '2-digit' })} —
        {fa(data.gamebanana_last.total)} مورد
        ({fa(data.gamebanana_last.created)} تازه، {fa(data.gamebanana_last.updated)} به روزرسانی{#if data.gamebanana_last.failed}، {fa(data.gamebanana_last.failed)} خطا{/if})
      {:else}
        هنوز اجرا نشده
      {/if}
    </p>

    <section class="overview" aria-label="شمارش ها">
      <div><strong>{fa(data.downloads_approved)}</strong><span>منتشرشده</span></div>
      <div><strong>{fa(data.downloads_pending)}</strong><span>در انتظار بررسی</span></div>
      <div><strong>{fa(data.tags_total)}<small> / {fa(data.tags_pending)}</small></strong><span>برچسب، در انتظار تأیید</span></div>
      <div><strong>{fa(data.sources_active)}<small> / {fa(data.sources)}</small></strong><span>منبع فعال</span></div>
      <div><strong>{fa(data.users)}</strong><span>کاربر</span></div>
      <div><strong>{fa(data.tickets_open)}</strong><span>تیکت باز</span></div>
      {#if data.capabilities?.analytics}
        <div>
          <a class="overview-visit" href="/admin/analytics">
            <strong>{fa(data.visits_today ?? 0)}</strong><span>بازدید امروز</span>
          </a>
        </div>
      {/if}
    </section>

    {#if data.comments_expiring?.length}
      <section class="expiring" aria-labelledby="expiring-head">
        <h2 id="expiring-head">نظر های در معرض حذف</h2>
        <p class="expiring-hint">این ها تا ۴۸ ساعت آینده بی ستاره می مونن و پاک می شن؛ «نگه دار» برای همیشه نگهشون می داره</p>
        {#if keepError}<p class="error">{keepError}</p>{/if}
        <ul>
          {#each data.comments_expiring as comment (comment.id)}
            <li>
              <div class="expiring-row">
                <strong><bdi dir="auto">{comment.author}</bdi></strong>
                <a class="link" href={comment.listing_url || `/downloads/${comment.listing_slug}`}>{comment.listing_title}</a>
                <small class="muted">تا {faDate(comment.expires_at)}</small>
                <button class="btn small secondary" type="button" disabled={keepingId === comment.id}
                        onclick={() => keepComment(comment)}>
                  {keepingId === comment.id ? '…' : 'نگه دار'}
                </button>
              </div>
              <p class="muted small">{comment.excerpt}</p>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    <section class="section-links" aria-label="بخش های پنل">
      {#each [...groups, ...(ownerGroup ? [ownerGroup] : [])] as group (group.key)}
        <div>
          <h2>{group.label}</h2>
          {#each group.items.filter((item) => item.key !== 'home') as item (item.key)}
            {@const badge = countOf(data, item.count)}
            <a href={item.href}>
              <strong>{item.label}{#if badge > 0}<span class="n">{fa(badge)}</span>{/if}</strong>
              <small>{item.hint}</small>
            </a>
          {/each}
        </div>
      {/each}
    </section>

    {#if data.owner}
      <p class="row-sub owner-line">
        مالک: <span dir="ltr">{data.owner.github_username || 'تنظیم نشده'}</span>
        {#if !data.owner.authenticated}<span class="warn">· حساب مالک هنوز تأیید نشده</span>{/if}
      </p>
    {/if}
  {/if}
</AdminShell>

<style>
  .gb-line{margin:var(--s4) 0 0}
  .overview-visit{display:block;color:inherit}
  .overview-visit:hover span{color:var(--ink)}
  .owner-line{margin:var(--s5) 0 0}
  .expiring{margin:var(--s5) 0 0;border:0;border-radius:0;padding:var(--s4)}
  .expiring h2{font-size:var(--fs-h3);margin:0 0 4px}
  .expiring-hint{margin:0 0 var(--s3);font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
  .expiring ul{list-style:none;margin:0;padding:0;display:grid;gap:var(--s2)}
  .expiring li{border-top:0;padding-top:var(--s2)}
  .expiring li:first-child{border-top:0;padding-top:0}
  .expiring-row{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
  .expiring-row small{margin-inline-start:auto}
  .expiring p{margin:2px 0 0}
</style>
