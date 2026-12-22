<script lang="ts">
  /**
   * /downloads — the whole directory through the shared DirectoryView: search, kind,
   * source, company, tag and sort all on one filter bar, then the ListRow grid.
   */
  import { page } from '$app/state';
  import DirectoryView from '$lib/components/DirectoryView.svelte';
  import GlassHub from '$lib/components/GlassHub.svelte';
  import Seo from '$lib/components/Seo.svelte';
  import DownloadSoon from '$lib/components/DownloadSoon.svelte';
  import { countDownload, firstPartUrl, requestDownload, DownloadRequestError } from '$lib/tracking';
  import { api } from '$lib/api';
  import { breadcrumbLd, collectionItemsLd, collectionPageLd, downloadsView } from '$lib/seo';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let items = $derived(data.items);
  let total = $derived(data.total);
  let sources = $derived(data.sources);
  let companies = $derived((data as any).companies ?? []);
  let signedIn = $derived(Boolean(data.currentUser));
  let savedMap = $state<Record<string, boolean>>({});
  let busySlug = $state('');
  let downloadBusySlug = $state('');
  let downloadPrompt = $state('');
  let downloadError = $state('');
  let downloadSoon = $state(false);
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');

  let dlStats = $derived.by(() => {
    const list = (items as any[]) ?? [];
    const out: { label: string; value: number }[] = [];
    if (Number(total || 0) > 0) out.push({ label: locale === 'en' ? 'approved links' : 'لینک تأییدشده', value: Number(total) });
    if (sources.length) out.push({ label: locale === 'en' ? 'sources' : 'منبع', value: sources.length });
    const downloads = list.reduce((sum, item) => sum + Number(item?.download_count || 0), 0);
    if (downloads > 0) out.push({ label: locale === 'en' ? 'downloads' : 'دانلود', value: downloads });
    return out;
  });
  let dlWallItems = $derived.by(() =>
    ((items as any[]) ?? [])
      .filter((item) => item && item.slug)
      .slice(0, 48)
      .map((item) => ({ ...item, href: `/downloads/${item.slug}` }))
  );

  async function startCardDownload(item: any) {
    downloadPrompt = '';
    downloadError = '';
    if (item?.first_part_hosted) {
      if (!signedIn) {
        downloadPrompt = 'برای دانلود یه ورود کوچیک لازمه.';
        return;
      }
      if (downloadBusySlug) return;
      downloadBusySlug = String(item.slug ?? '');
      try {
        const result = await requestDownload(String(item.slug ?? ''), 1, null);
        if (result.ready && result.url) {
          if (result.external) window.open(result.url, '_blank', 'noopener,noreferrer');
          else window.location.assign(result.url);
        } else {
          downloadSoon = true;
        }
      } catch (cause) {
        if (cause instanceof DownloadRequestError && cause.status === 401) {
          downloadPrompt = 'برای دانلود یه ورود کوچیک لازمه.';
        } else {
          downloadError = cause instanceof Error ? cause.message : 'دانلود شروع نشد؛ یه بار دیگه بزن';
        }
      } finally {
        downloadBusySlug = '';
      }
      return;
    }
    countDownload(String(item?.slug ?? ''), 1);
  }

  const isSaved = (item: any) => savedMap[item.slug] ?? Boolean(item.in_library ?? item.favourite);

  const TITLE_FA = 'دانلود بازی، مود و فارسی‌ساز با لینک سایت منبع | دایرکتوری ریتروهاب';
  const DESC_FA =
    'فهرست لینک‌های تأییدشدهٔ بازی، مود و فارسی‌ساز همراه با سایت منبع، نام معرفی‌کننده و بررسی پیش از انتشار؛ با فیلتر نوع، منبع و برچسب';
  let view = $derived(downloadsView(page.url));
  let pageItems = $derived(
    (items as any[]).filter((item) => item?.slug).map((item) => ({
      name: String(item.title ?? ''),
      path: `/downloads/${item.slug}`,
      image: item.cover || ''
    }))
  );

  async function toggleSave(slug: string) {
    if (busySlug) return;
    busySlug = slug;
    const before = isSaved((items as any[]).find((item: any) => item.slug === slug) ?? {});
    savedMap = { ...savedMap, [slug]: !before };
    try {
      const result = await api<{ in_library: boolean }>(`/api/downloads/${encodeURIComponent(slug)}/library`, { method: 'POST' });
      savedMap = { ...savedMap, [slug]: Boolean(result.in_library) };
    } catch {
      savedMap = { ...savedMap, [slug]: before };
    } finally {
      busySlug = '';
    }
  }
</script>

<Seo
  title={locale === 'en' ? 'Downloads directory: games, mods and localizations with their source | Ritro' : TITLE_FA}
  description={locale === 'en' ? 'Approved download links for games, mods and Persian localizations, each with its source site, contributor and a review before publishing.' : DESC_FA}
  path={view.path}
  robots={view.robots}
  keywords="دانلود بازی, دانلود ماد, دانلود فارسی‌ساز, دانلود ابزار بازی, دانلود بازی کامپیوتر, نسخه کامپیوتر, دایرکتوری دانلود, ریتروهاب"
  {locale}
  jsonld={[
    collectionPageLd({ name: TITLE_FA, description: DESC_FA, path: view.path, items: pageItems, breadcrumb: [{ name: 'دانلود‌ها', path: '/downloads' }] }),
    collectionItemsLd(TITLE_FA, view.path, pageItems),
    breadcrumbLd([{ name: 'دانلود‌ها', path: '/downloads' }])
  ]}
/>

<GlassHub
  mode="compact"
  {locale}
  stats={dlStats}
  items={dlWallItems}
  wallEyebrow="RITRO / WALL"
  wallTitle={locale === 'en' ? 'Cover wall' : 'دیوار کاورها'}
/>

<DirectoryView
  eyebrow="RITRO / DOWNLOADS"
  title={locale === 'en' ? 'Downloads directory' : 'دایرکتوری دانلود'}
  description={locale === 'en'
    ? 'Download links for localizations, mods and tools, each with its source site and contributor. Every link is reviewed before it is published.'
    : 'لینک دانلود فارسی‌سازها، مود‌ها و ابزارها، همراه با منبع اصلی و اسم معرفی‌کننده. هر لینک قبل از انتشار بررسی می‌شه'}
  basePath="/downloads"
  q={data.q}
  kind={data.kind}
  source={data.source}
  tag={data.tag}
  company={(data as any).company ?? ''}
  platform={(data as any).platform ?? 'win'}
  year_from={(data as any).year_from ?? ''}
  year_to={(data as any).year_to ?? ''}
  min_rating={(data as any).min_rating ?? ''}
  size_min={(data as any).size_min ?? ''}
  size_max={(data as any).size_max ?? ''}
  sort={data.sort}
  focus={Boolean((data as any).focus)}
  {items}
  {total}
  {sources}
  {companies}
  topTags={data.topTags ?? []}
  {locale}
  {signedIn}
  saved={Object.fromEntries((items as any[]).map((item) => [item.slug, isSaved(item)]))}
  onToggle={toggleSave}
  downloadHref={(item) => firstPartUrl(item as any) || ''}
  onDownload={startCardDownload}
  ads={((data as any).siteContent?.ads ?? [])}
/>

{#if downloadPrompt}<p class="page-wrap signin-line" role="alert">{downloadPrompt} <a class="link" href="/auth">وارد شو</a></p>{/if}
{#if downloadError}<p class="page-wrap error" role="alert">{downloadError}</p>{/if}
<DownloadSoon bind:open={downloadSoon} />
