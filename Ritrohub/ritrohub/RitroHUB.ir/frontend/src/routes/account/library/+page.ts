import type { PageLoad } from './$types';
import type { LibraryItem } from '$lib/api';

export const load: PageLoad = async ({ fetch }) => {
  try {
    // GET /api/account/library; /api/account/favourites is the same endpoint under its old name.
    const response = await fetch('/api/account/library');
    if (response.status === 401) return { items: [] as LibraryItem[], total: 0, signedIn: false };
    if (!response.ok) throw new Error('library');
    const payload = await response.json();
    return { items: (payload.items ?? []) as LibraryItem[], total: Number(payload.total ?? 0), signedIn: true };
  } catch {
    return { items: [] as LibraryItem[], total: 0, signedIn: true };
  }
};
