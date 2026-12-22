import type { PageLoad } from './$types';
import type { TagItem } from '$lib/api';

export const load: PageLoad = async ({ fetch }) => {
  try {
    const response = await fetch('/api/tags?limit=120');
    if (!response.ok) throw new Error('tags');
    const payload = await response.json();
    return { tags: (payload.items ?? []) as TagItem[], total: Number(payload.total ?? 0) };
  } catch {
    return { tags: [] as TagItem[], total: 0 };
  }
};
