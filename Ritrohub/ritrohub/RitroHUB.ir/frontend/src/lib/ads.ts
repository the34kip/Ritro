/**
 * Release 80: inline ads. The same ad slots the owner manages in /admin/identity (active,
 * published, weight, start/end window) can also sit as items inside the listing rows and
 * lists, marked «تبلیغ». Weighted pick without replacement so one ad never repeats in a list.
 */
export type AdSlot = {
  image_url: string;
  url: string;
  title?: string;
  text?: string;
  order?: number;
  active: boolean;
  published?: boolean;
  weight?: number;
  starts_at?: string;
  ends_at?: string;
};

function boundary(raw: unknown, endOfDay: boolean): number | null {
  const text = String(raw ?? '').trim();
  if (!text) return null;
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (dateOnly) {
    const [, y, m, d] = dateOnly;
    return Date.UTC(Number(y), Number(m) - 1, Number(d), endOfDay ? 23 : 0, endOfDay ? 59 : 0, endOfDay ? 59 : 0);
  }
  const parsed = Date.parse(text);
  return Number.isFinite(parsed) ? parsed : null;
}

export function adHasContent(ad: AdSlot): boolean {
  return Boolean(String(ad?.image_url ?? '').trim() || String(ad?.title ?? '').trim() || String(ad?.text ?? '').trim());
}

export function adIsLive(ad: AdSlot, now = Date.now()): boolean {
  if (!ad || !ad.active || ad.published === false || !adHasContent(ad)) return false;
  const start = boundary(ad.starts_at, false);
  const end = boundary(ad.ends_at, true);
  if (start !== null && now < start) return false;
  if (end !== null && now > end) return false;
  return true;
}

export function adWeight(ad: AdSlot): number {
  const value = Number(ad?.weight ?? 10);
  if (!Number.isFinite(value)) return 10;
  return Math.max(1, Math.min(100, Math.round(value)));
}

/** Pick up to `count` live ads by weight, never the same slot twice. */
export function pickInlineAds(ads: AdSlot[] | undefined | null, count: number, now = Date.now()): AdSlot[] {
  const live = (ads ?? []).filter((ad) => adIsLive(ad, now));
  const out: AdSlot[] = [];
  const bag = [...live];
  while (out.length < count && bag.length) {
    const total = bag.reduce((sum, ad) => sum + adWeight(ad), 0);
    let roll = Math.random() * total;
    let at = 0;
    for (let i = 0; i < bag.length; i += 1) {
      roll -= adWeight(bag[i]);
      if (roll <= 0) { at = i; break; }
      at = i;
    }
    out.push(bag[at]);
    bag.splice(at, 1);
  }
  return out;
}

/** Distinct insertion indexes in `1..total-1` for inline items. */
export function randomPositions(total: number, count: number): number[] {
  if (total < 3 || count < 1) return [];
  const max = Math.min(count, total - 2, 3);
  const pool: number[] = [];
  for (let i = 1; i < total; i += 1) pool.push(i);
  for (let i = pool.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, max).sort((a, b) => a - b);
}
