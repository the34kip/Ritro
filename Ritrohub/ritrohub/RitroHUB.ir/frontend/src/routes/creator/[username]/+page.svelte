<script lang="ts">
  /** /creator/<username> — release 110 public creator page. */
  import Seo from '$lib/components/Seo.svelte';
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import RoleStar from '$lib/components/RoleStar.svelte';
  import ProBadge from '$lib/components/ProBadge.svelte';
  import { faDate } from '$lib/dates';
  import { safeMediaUrl } from '$lib/api';
  import { breadcrumbLd } from '$lib/seo';

  let { data } = $props();
  let creator = $derived<any>(data.creator ?? {});
  let listings = $derived<any[]>(Array.isArray(creator.listings) ? creator.listings : []);
  let projects = $derived<any[]>(Array.isArray(creator.github_projects) ? creator.github_projects : []);
  let submissions = $derived<any[]>(Array.isArray(creator.submissions) ? creator.submissions : []);
  let avatar = $derived(safeMediaUrl(creator.avatar_url));
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  let listingPathById = $derived<Record<number, string>>(
    Object.fromEntries(listings.filter((item: any) => item?.id).map((item: any) => [Number(item.id), String(item.url ?? '')]))
  );
  let joined = $derived(
    creator.joined_at ? new Date(creator.joined_at).toLocaleDateString('fa-IR', { year: 'numeric', month: 'long', timeZone: 'Asia/Tehran' }) : ''
  );
  let title = $derived(`${creator.display_name || creator.username || 'سازنده'} | سازنده‌های ریتروهاب`);
  let description = $derived(
    `صفحهٔ ${creator.display_name || creator.username || 'سازنده'} در ریتروهاب؛ ${fa(Number(creator.listings_count || 0))} مطلب تأییدشده، ${fa(Number(creator.github_projects_count || 0))} پروژهٔ گیت‌هاب و ${fa(Number(creator.submissions_count || 0))} ارسال مطلب.`
  );
</script>

<Seo
  {title}
  {description}
  path={`/creator/${creator.username ?? ''}`}
  jsonld={breadcrumbLd([
    { name: 'سازنده‌ها', path: '/collections' },
    { name: creator.display_name || creator.username || 'سازنده', path: `/creator/${creator.username ?? ''}` }
  ])}
  {locale}
/>

<section class="page-wrap creator-page">
  <header class="creator-head">
    <span class="eyebrow">CREATOR</span>
    <div class="creator-row">
      <span class="creator-avatar" aria-hidden="true">
        {#if avatar}<img src={avatar} alt="" width="72" height="72" loading="lazy" decoding="async" referrerpolicy="no-referrer" />{:else}{(creator.display_name || creator.username || 'R').trim().slice(0, 1)}{/if}
      </span>
      <div class="creator-who">
        <h1><bdi dir="auto">{creator.display_name || creator.username}</bdi><RoleStar role={creator.role ?? ''} pro={Boolean(creator.is_pro)} size={18} />{#if creator.is_pro}<ProBadge size="md" />{/if}</h1>
        <p class="creator-handle" dir="ltr">@{creator.username}</p>
        {#if creator.bio}<p class="creator-bio" dir="auto">{creator.bio}</p>{/if}
        <p class="muted creator-joined">
          {#if joined}از {joined}{/if}
          {#if creator.member_url} · <a class="link" href={creator.member_url}>صفحهٔ کاربری</a>{/if}
        </p>
      </div>
    </div>
    <dl class="creator-stats">
      <div><dt>مطلب تأییدشده</dt><dd>{fa(Number(creator.listings_count || 0))}</dd></div>
      <div><dt>پروژهٔ گیت‌هاب</dt><dd>{fa(Number(creator.github_projects_count || 0))}</dd></div>
      <div><dt>ارسال مطلب</dt><dd>{fa(Number(creator.submissions_count || 0))}</dd></div>
    </dl>
  </header>

  {#if listings.length}
    <section class="creator-section" aria-labelledby="creator-listings-title">
      <header class="section-head">
        <div class="titles"><span class="eyebrow">LISTINGS</span><h2 id="creator-listings-title">مطالب تأییدشده</h2></div>
      </header>
      <div class="creator-grid">
        {#each listings as item, index (item.id ?? index)}
          <PortraitTile card={item} index={index} signedIn={false} {locale} />
        {/each}
      </div>
    </section>
  {/if}

  {#if projects.length}
    <section class="creator-section" aria-labelledby="creator-projects-title">
      <header class="section-head">
        <div class="titles"><span class="eyebrow">GITHUB</span><h2 id="creator-projects-title">پروژه‌های گیت‌هاب</h2></div>
      </header>
      <div class="gh-grid">
        {#each projects as project (project.id)}
          <article class="gh-card">
            <header class="gh-card-head">
              <a class="gh-name" href={project.url} target="_blank" rel="noopener noreferrer" dir="ltr">{project.full_name}</a>
              <span class="gh-stars">{fa(Number(project.stars || 0))} ★</span>
            </header>
            <p class="gh-desc">{project.description || 'توضیحی برای این ریپو ثبت نشده.'}</p>
            <div class="gh-meta">
              {#if project.language}<span class="gh-chip" dir="ltr">{project.language}</span>{/if}
              {#if project.last_release_tag}<span class="gh-chip" dir="ltr">{project.last_release_tag}</span>{/if}
            </div>
            <footer class="gh-links">
              <a class="link" href={project.url} target="_blank" rel="noopener noreferrer">دیدن ریپو</a>
              <a class="link" href={project.last_release_url || project.releases_url} target="_blank" rel="noopener noreferrer">Releases</a>
            </footer>
          </article>
        {/each}
      </div>
    </section>
  {/if}

  {#if submissions.length}
    <section class="creator-section" aria-labelledby="creator-subs-title">
      <header class="section-head">
        <div class="titles"><span class="eyebrow">SUBMISSIONS</span><h2 id="creator-subs-title">ارسال‌های تأییدشده</h2></div>
      </header>
      <ul class="sub-list">
        {#each submissions as sub (sub.id)}
          <li class="sub-row">
            <span class="sub-kind">{sub.kind_label}</span>
            {#if sub.listing_id && listingPathById[Number(sub.listing_id)]}
              <a class="sub-title" href={listingPathById[Number(sub.listing_id)]}>{sub.title}</a>
            {:else}
              <span class="sub-title">{sub.title}</span>
            {/if}
            {#if sub.created_at}<span class="muted sub-date">{faDate(sub.created_at)}</span>{/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if !listings.length && !projects.length && !submissions.length}
    <p class="muted empty-creator">هنوز مطلب تأییدشده‌ای برای این حساب ثبت نشده.</p>
  {/if}
</section>

<style>
  .creator-page{display:grid;gap:var(--s5);padding-bottom:64px}
  .creator-head{display:grid;gap:var(--s4);padding:var(--s4);background:var(--surface-2)}
  .creator-row{display:flex;align-items:center;gap:var(--s4);flex-wrap:wrap}
  .creator-avatar{display:grid;place-items:center;width:72px;height:72px;flex:none;background:var(--paper);font-family:var(--face-display);font-size:28px;font-weight:800;color:var(--accent);overflow:hidden}
  .creator-avatar img{width:100%;height:100%;object-fit:cover}
  .creator-who{display:grid;gap:4px;min-width:0}
  .creator-who h1{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0}
  .creator-handle{margin:0;color:var(--w-56);font-size:var(--fs-cap);direction:ltr;text-align:start}
  .creator-bio{margin:4px 0 0;color:var(--text);font-size:var(--fs-meta);line-height:1.9;max-width:70ch}
  .creator-joined{margin:0;font-size:var(--fs-cap)}
  .creator-stats{display:flex;gap:var(--s5);flex-wrap:wrap;margin:0}
  .creator-stats div{display:grid;gap:2px}
  .creator-stats dt{font-size:var(--fs-cap);color:var(--w-56)}
  .creator-stats dd{margin:0;font-family:var(--face-display);font-size:var(--fs-h3);font-weight:800;color:var(--ink)}
  .creator-section{display:grid;gap:var(--s3)}
  .creator-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:var(--s3)}
  .gh-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:var(--s3)}
  .gh-card{display:flex;flex-direction:column;gap:10px;min-width:0;padding:var(--s3);background:var(--surface-2)}
  .gh-card:hover{background:var(--surface-3)}
  .gh-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:8px}
  .gh-name{font-family:var(--face-display);font-weight:800;font-size:var(--fs-meta);color:var(--ink);overflow-wrap:anywhere;line-height:1.5}
  .gh-name:hover{color:var(--accent)}
  .gh-stars{flex:none;font-size:var(--fs-cap);color:var(--w-72)}
  .gh-desc{margin:0;font-size:var(--fs-cap);line-height:1.9;color:var(--w-72);overflow-wrap:anywhere}
  .gh-meta{display:flex;gap:6px;flex-wrap:wrap;margin-top:auto}
  .gh-chip{font-size:11px;padding:2px 6px;background:var(--paper);color:var(--w-72)}
  .gh-links{display:flex;gap:12px;flex-wrap:wrap;font-size:var(--fs-cap)}
  .sub-list{list-style:none;margin:0;padding:0;display:grid;gap:6px}
  .sub-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 12px;background:var(--surface-2)}
  .sub-kind{font-size:11px;padding:2px 6px;background:var(--paper);color:var(--accent)}
  .sub-title{color:var(--ink);font-weight:700}
  .sub-date{font-size:var(--fs-cap);margin-inline-start:auto}
  .empty-creator{padding:var(--s5);background:var(--surface-2)}
</style>
