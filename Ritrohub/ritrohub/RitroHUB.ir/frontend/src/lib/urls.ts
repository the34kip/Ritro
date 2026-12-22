/**
 * The site's public addresses, read from the payload (R1-lite23).
 *
 * The owner asked for one shape: `/<title-slug>/<Kind>/<id>` (e.g. `/Deadlock/Mod/5739194`),
 * with `/<slug>/<Kind>/<id>/updates` for the full patch feed, and `/member/<public_id>` for a
 * person. The slug is built in one place only — the API (`app/services/urls.py`) — and every
 * card, row, feed entry, sitemap line and share link copies `url` from there, so two languages
 * can never come up with two addresses for one listing.
 *
 * `listingPath()` keeps working for an old cached row that predates `url`: it falls back to
 * the old `/downloads/<slug>` form, which the site 301s to the canonical one.
 */

export type PathItem = {
  url?: string;
  company?: { slug?: string } | null;
  slug?: string;
  id?: number;
  title?: string;
  kind?: string;
  share_image?: string;
  updates_url?: string;
};

/** The address of one listing, as the API named it. */
export function listingPath(item: PathItem | null | undefined): string {
  const direct = String(item?.url ?? '').trim();
  if (direct.startsWith('/')) return direct;
  const slug = String(item?.slug ?? '').trim();
  return slug ? `/downloads/${encodeURIComponent(slug)}` : '/downloads';
}

/** The social card of one listing (`/share/<id>.png`). */
export function shareImagePath(item: PathItem | null | undefined): string {
  const direct = String(item?.share_image ?? '').trim();
  if (direct.startsWith('/')) return direct;
  const id = Number(item?.id ?? 0);
  return id > 0 ? `/share/${id}.webp` : '';
}

/** The full patch feed of one listing. */
export function updatesPath(item: PathItem | null | undefined): string {
  const direct = String(item?.updates_url ?? '').trim();
  if (direct.startsWith('/')) return direct;
  return `${listingPath(item)}/updates`;
}

/** One company filter in the directory (`/downloads?company=<slug>`). */
export function companyPath(item: { slug?: string } | null | undefined): string {
  const slug = String(item?.slug ?? '').trim();
  return slug ? `/downloads?company=${encodeURIComponent(slug)}` : '/downloads';
}

/** The public profile of an account, by its public id — never its numeric id. */
export function memberPath(publicId: string | null | undefined): string {
  const value = String(publicId ?? '').trim();
  return value ? `/member/${encodeURIComponent(value)}` : '';
}

/** Telegram's own share sheet: `/share/url?url=…&text=…`. */
export function telegramShareUrl(url: string, text = ''): string {
  const params = new URLSearchParams({ url });
  if (text) params.set('text', text);
  return `https://t.me/share/url?${params.toString()}`;
}
