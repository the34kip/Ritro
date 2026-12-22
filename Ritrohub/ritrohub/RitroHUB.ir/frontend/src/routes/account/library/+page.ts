import { redirect } from '@sveltejs/kit';
import type { PageLoad } from './$types';

// Owner 2026-12-23: profile and account are one page now; the old library address lands there.
export const load: PageLoad = async () => {
  redirect(308, '/account#library');
};
