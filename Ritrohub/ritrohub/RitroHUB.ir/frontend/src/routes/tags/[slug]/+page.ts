import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';
import type { DownloadItem, TagItem } from '$lib/api';

export const load: PageLoad = async ({ fetch, params, url }) => {
  const kind = url.searchParams.get('kind') ?? '';
  const sort = url.searchParams.get('sort') ?? 'newest';
  const query = new URLSearchParams({ sort });
  if (kind) query.set('kind', kind);
  try {
    const [response, tagsResponse] = await Promise.all([
      fetch(`/api/tags/${encodeURIComponent(params.slug)}?${query.toString()}`),
      fetch('/api/downloads/tags').then((r) => (r.ok ? r.json() : { items: [] })).catch(() => ({ items: [] }))
    ]);
    if (response.status === 404) throw error(404, 'این برچسب پیدا نشد');
    if (!response.ok) throw error(response.status, 'مطالب این برچسب نیامد؛ یه بار دیگه بزن');
    const payload = await response.json();
    const topTags = ((tagsResponse.items ?? []) as { tag?: string; slug?: string; count?: number }[])
      .filter((row) => row?.tag)
      .map((row) => ({ label: String(row.tag), slug: row.slug, count: row.count }));
    return {
      tag: payload.tag as TagItem,
      items: (payload.items ?? []) as DownloadItem[],
      total: Number(payload.total ?? 0),
      kinds: (payload.kinds ?? []) as { value: string; label: string }[],
      topTags,
      kind,
      sort
    };
  } catch (cause) {
    if (cause && typeof cause === 'object' && 'status' in cause) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ اینترنتت رو چک کن و یه بار دیگه بزن');
  }
};
