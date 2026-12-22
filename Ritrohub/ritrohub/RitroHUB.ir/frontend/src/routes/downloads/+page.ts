import type { PageLoad } from './$types';

export type DownloadItem = {
  id: number; slug: string; title: string; kind: string; kind_label: string;
  summary: string; description: string; cover: string; images: string[]; tags: string[];
  source_site_name: string; source_site_url: string; source_site_logo: string;
  file_size_label: string; contributor_name: string; download_count: number; view_count: number;
  parts_count: number; published_at: string | null;
  publisher?: string; version?: string; latest_version?: string;
  patch_count?: number; last_update_at?: string | null;
  first_part_url?: string;
  first_part_hosted?: boolean;
  rating_avg?: number; rating_count?: number;
  in_library?: boolean; favourite?: boolean;
  company?: { slug?: string; name?: string } | null;
};

type CompanyRow = { slug: string; name: string; logo?: string };

export const load: PageLoad = async ({ fetch, url }) => {
  const q = url.searchParams.get('q') ?? '';
  const source = url.searchParams.get('source') ?? '';
  const sort = url.searchParams.get('sort') ?? 'newest';
  const kind = url.searchParams.get('kind') ?? '';
  const tag = url.searchParams.get('tag') ?? '';
  const company = url.searchParams.get('company') ?? '';
  // Release 110: advanced filters — platform defaults to Windows, then release year
  // range, minimum rating and size range in MB.
  const platform = url.searchParams.get('platform') ?? 'win';
  const year_from = url.searchParams.get('year_from') ?? '';
  const year_to = url.searchParams.get('year_to') ?? '';
  const min_rating = url.searchParams.get('min_rating') ?? '';
  const size_min = url.searchParams.get('size_min') ?? '';
  const size_max = url.searchParams.get('size_max') ?? '';
  const focus = url.searchParams.has('focus');
  const params = new URLSearchParams({ limit: '24', sort, platform });
  if (q) params.set('q', q);
  if (source) params.set('source', source);
  if (kind) params.set('kind', kind);
  if (tag) params.set('tag', tag);
  if (company) params.set('company', company);
  if (year_from) params.set('year_from', year_from);
  if (year_to) params.set('year_to', year_to);
  if (min_rating) params.set('min_rating', min_rating);
  if (size_min) params.set('size_min', size_min);
  if (size_max) params.set('size_max', size_max);
  try {
    const [list, sources, tags, companies] = await Promise.all([
      fetch(`/api/downloads?${params.toString()}`).then((r) => (r.ok ? r.json() : { items: [], total: 0 })),
      fetch('/api/downloads/sources').then((r) => (r.ok ? r.json() : { items: [] })).catch(() => ({ items: [] })),
      fetch('/api/downloads/tags').then((r) => (r.ok ? r.json() : { items: [] })).catch(() => ({ items: [] })),
      fetch('/api/companies?limit=200').then((r) => (r.ok ? r.json() : { items: [] })).catch(() => ({ items: [] }))
    ]);
    return {
      items: (list.items ?? []) as DownloadItem[],
      total: Number(list.total ?? 0),
      sources: (sources.items ?? []) as { source_site: string; count: number }[],
      topTags: (tags.items ?? []) as { tag: string; slug?: string; count?: number }[],
      companies: ((companies.items ?? []) as CompanyRow[]).filter((row) => row?.slug).slice(0, 40),
      q, source, sort, kind, tag, company, platform, year_from, year_to, min_rating, size_min, size_max, focus
    };
  } catch {
    return {
      items: [] as DownloadItem[], total: 0, sources: [], topTags: [], companies: [] as CompanyRow[],
      q, source, sort, kind, tag, company, platform, year_from, year_to, min_rating, size_min, size_max, focus
    };
  }
};
