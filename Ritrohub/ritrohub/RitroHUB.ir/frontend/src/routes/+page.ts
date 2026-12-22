import type { PageLoad } from './$types';
import type { Feed } from '$lib/api';

export const load: PageLoad = async ({ fetch }) => {
  try {
    const response = await fetch('/api/feed');
    if (response.ok) return { feed: (await response.json()) as Feed };
  } catch { /* the page still renders its sections empty while the API is unavailable */ }
  return { feed: null as Feed | null };
};
