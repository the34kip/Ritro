import type { PageLoad } from './$types';

/** /collections — public collections made by accounts, plus the create form for signed-in users. */
export const load: PageLoad = async ({ fetch, parent }) => {
  const layout = await parent();
  const safe = async (url: string) => {
    try {
      const response = await fetch(url);
      if (!response.ok) return null;
      return await response.json();
    } catch {
      return null;
    }
  };
  const [list, mine, picker] = await Promise.all([
    safe('/api/collections?limit=60'),
    layout.currentUser ? safe('/api/account/collections') : Promise.resolve(null),
    safe('/api/downloads?limit=60&platform=win')
  ]);
  return {
    collections: (list?.items ?? []) as any[],
    total: Number(list?.total ?? 0),
    mine: (mine?.items ?? []) as any[],
    picker: (picker?.items ?? []) as any[],
    signedIn: Boolean(layout.currentUser),
    currentUser: layout.currentUser ?? null,
    locale: layout.locale ?? 'fa'
  };
};
