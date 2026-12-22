/**
 * The canonical `/<slug>/<Kind>/<id>` address check (R1 release6).
 *
 * The id is the only thing that has to be right: the API answers the listing by id and
 * names its canonical address in `listing.url`. Any difference in slug or kind is a 301 to
 * that address, never a 404 — a 404 is only the API's own 404.
 */

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export function nfc(value: unknown): string {
  return String(value ?? '').normalize('NFC');
}

export type AddressParts = { slug: string; kind: string; id: string };

/** Split the API's canonical path into decoded slug (NFC), kind and decimal id. */
export function canonicalParts(canonicalUrl: string | null | undefined): AddressParts | null {
  const raw = String(canonicalUrl ?? '').trim().split('?')[0];
  const parts = raw.split('/').filter(Boolean);
  if (parts.length < 3) return null;
  return {
    slug: nfc(safeDecode(parts[0])),
    kind: parts[1],
    id: parts[2]
  };
}

/**
 * True when the opened address already equals the API's canonical address.
 * Slug is decoded and compared in NFC (case-sensitive); kind is case-insensitive; id decimal.
 */
export function listingAddressMatches(
  canonicalUrl: string | null | undefined,
  slug: string | null | undefined,
  kind: string | null | undefined,
  id: string | number | null | undefined
): boolean {
  const wanted = canonicalParts(canonicalUrl);
  if (!wanted) return false;
  const givenSlug = nfc(safeDecode(String(slug ?? '')));
  const givenKind = String(kind ?? '').toLowerCase();
  const givenId = String(id ?? '').trim();
  return givenSlug === wanted.slug && givenKind === wanted.kind.toLowerCase() && givenId === wanted.id;
}

/** The 301 target: the API's canonical path (with leading slash) plus the query string. */
export function canonicalTarget(canonicalUrl: string, search = ''): string {
  const raw = String(canonicalUrl ?? '').trim();
  const path = raw.startsWith('/') ? raw : `/${raw}`;
  if (!search) return path;
  return `${path}${search.startsWith('?') ? search : `?${search}`}`;
}
