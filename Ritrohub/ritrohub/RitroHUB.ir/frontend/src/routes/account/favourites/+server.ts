/**
 * /account/favourites → /account/library
 *
 * The page was renamed when the star stopped meaning "favourite": the star is now a 1–5
 * rating and the bookmark is the library. This route stays as a permanent redirect so an
 * old bookmark, a shared link or a search result still lands on the page it meant.
 */
import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = ({ url }) => {
  redirect(308, `/account/library${url.search}`);
};
