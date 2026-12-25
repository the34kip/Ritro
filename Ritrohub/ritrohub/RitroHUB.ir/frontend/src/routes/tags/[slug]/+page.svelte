<script lang="ts">
  /**
   * /tags/[slug] — one tag through the same DirectoryView as /downloads: the kind chips
   * and the sort select on the one filter bar, the ListRow grid below. The tag itself is
   * locked (the page is its view), so the tag row is hidden.
   */
  import { page } from '$app/state';
  import DirectoryView from '$lib/components/DirectoryView.svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { breadcrumbLd, collectionItemsLd, collectionPageLd, plainText } from '$lib/seo';
  import { api } from '$lib/api';
  import { countDownload, firstPartUrl, requestDownload, DownloadRequestError } from '$lib/tracking';
  import type { RowItem } from '$lib/components/ListRow.svelte';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let tag = $derived(data.tag);
  let items = $derived(data.items ?? []);
  let signedIn = $derived(Boolean(data.currentUser));
  let savedMap = $state<Record<string, boolean>>({});
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  let base = $derived(`/tags/${encodeURIComponent(tag.slug)}`);
  let headTitle = $derived(`دانلود ${tag.name} — بازی، ماد و فارسی ساز | ${fa(tag.usage_count)} مطلب در ریتروهاب`);
  let headDescription = $derived(
    plainText(`دانلود بازی، ماد، فارسی ساز و ابزار با برچسب «${tag.name}» در ریتروهاب: ${fa(tag.usage_count)} مورد${tag.aliases?.length ? `، با نام های دیگر ${tag.aliases.join('، ')}` : ''}. هر مطلب با نسخه، حجم، لینک دانلود و امتیاز کاربران؛ فیلتر بر اساس نوع و مرتب سازی بر اساس امتیاز یا بازدید.`, 200)
  );
  let headKeywords = $derived(
    [`دانلود ${tag.name}`, tag.name, `دانلود بازی ${tag.name}`, `ماد ${tag.name}`, `فارسی ساز ${tag.name}`, ...(tag.aliases ?? [])].filter(Boolean).join('، ')
  );
  let pageItems = $derived(
    items.filter((item) => item?.slug).map((item) => ({
      name: String(item.title ?? ''),
      path: `/downloads/${item.slug}`,
      image: item.cover || ''
    }))
  );

  const isSaved = (item: any) => savedMap[item.slug] ?? Boolean(item.in_library ?? item.favourite);

  async function toggleSave(slug: string) {
    const before = isSaved((items as any[]).find((item: any) => item.slug === slug) ?? {});
    savedMap = { ...savedMap, [slug]: !before };
    try {
      const result = await api<{ in_library: boolean }>(`/api/downloads/${encodeURIComponent(slug)}/library`, { method: 'POST' });
      savedMap = { ...savedMap, [slug]: Boolean(result.in_library) };
    } catch {
      savedMap = { ...savedMap, [slug]: before };
    }
  }

  async function startDownload(item: any) {
    if (item?.first_part_hosted) {
      if (!signedIn) return;
      try {
        const result = await requestDownload(String(item.slug ?? ''), 1, null);
        if (result.ready && result.url) {
          if (result.external) window.open(result.url, '_blank', 'noopener,noreferrer');
          else window.location.assign(result.url);
        }
      } catch (cause) {
        if (!(cause instanceof DownloadRequestError)) { /* the card keeps its page link */ }
      }
      return;
    }
    countDownload(String(item?.slug ?? ''), 1);
  }
</script>

<Seo
  title={headTitle}
  description={headDescription}
  path={base}
  keywords={headKeywords}
  {locale}
  jsonld={[
    collectionPageLd({ name: headTitle, description: headDescription, path: base, items: pageItems, breadcrumb: [{ name: 'برچسب ها', path: '/tags' }, { name: tag.name, path: base }] }),
    collectionItemsLd(headTitle, base, pageItems),
    breadcrumbLd([{ name: 'برچسب ها', path: '/tags' }, { name: tag.name, path: base }])
  ]}
/>

<DirectoryView
  eyebrow="RITRO / TAG"
  title={`دانلود ${tag.name}`}
  description={`دانلود بازی، ماد و فارسی ساز با برچسب «${tag.name}» · ${fa(tag.usage_count)} مطلب${tag.aliases?.length ? ` · با نام های: ${tag.aliases.join('، ')}` : ''}`}
  basePath={base}
  kind={data.kind}
  sort={data.sort}
  lockedTag={tag.name}
  items={items as RowItem[]}
  total={data.total}
  topTags={data.topTags ?? []}
  {locale}
  {signedIn}
  saved={Object.fromEntries((items as any[]).map((item) => [item.slug, isSaved(item)]))}
  onToggle={toggleSave}
  downloadHref={(item) => firstPartUrl(item as any) || ''}
  onDownload={startDownload}
/>
