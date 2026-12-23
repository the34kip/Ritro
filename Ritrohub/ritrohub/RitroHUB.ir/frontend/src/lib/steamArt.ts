/**
 * Steam art slots. Each Steam App ID has one art type per UI slot (owner 14:59-15:00):
 *  - cover:    library_600x900 (2:3 vertical, card/library) -> covers/steam/<id>.webp
 *  - capsule:  library_capsule (1232x706, big horizontal)  -> capsules/steam/<id>.webp
 *  - header:   store header (460x215, small horizontal)    -> headers/steam/<id>.webp
 *  - hero:     library_hero (hero banners)                 -> heroes/steam/<id>.webp
 *  - logo:     transparent game logo                       -> logos/steam/<id>.png/.webp
 *  - logotype: wordmark                                    -> logotypes/steam/<id>.webp
 *  - gallery:  screenshots                                 -> gallery/steam/<id>-<n>.webp
 * Point-shop backgrounds are stored separately and never come from these slots.
 */
export const RITRO_IMG = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main';
export type SteamArtType = 'cover' | 'capsule' | 'header' | 'hero' | 'logo' | 'logotype' | 'gallery';

export function steamAppid(value: any): string {
  const raw = value?.steam_appid ?? value?.steam?.appid ?? value?.steam?.app_id ?? '';
  return String(raw ?? '').replace(/\D/g, '');
}

export function steamArtUrl(appid: string, type: SteamArtType, n = 1): string {
  const id = String(appid || '').replace(/\D/g, '');
  if (!id) return '';
  switch (type) {
    case 'cover': return `${RITRO_IMG}/covers/steam/${id}.webp`;
    case 'capsule': return `${RITRO_IMG}/capsules/steam/${id}.webp`;
    case 'header': return `${RITRO_IMG}/headers/steam/${id}.webp`;
    case 'hero': return `${RITRO_IMG}/heroes/steam/${id}.webp`;
    case 'logo': return `${RITRO_IMG}/logos/steam/${id}.png`;
    case 'logotype': return `${RITRO_IMG}/logotypes/steam/${id}.webp`;
    case 'gallery': return `${RITRO_IMG}/gallery/steam/${id}-${Math.max(1, Number(n) || 1)}.webp`;
    default: return '';
  }
}

/** Portrait 2:3 art for cards (Steam cover by App ID, else the stored cover). */
export function cardCover(card: any): string {
  const id = steamAppid(card);
  return id ? steamArtUrl(id, 'cover') : String(card?.cover ?? '');
}

/** Wide horizontal art: big wide tiles use library_capsule, small ones the 460x215 header. */
export function cardWide(card: any, size: 'sm' | 'md' | 'lg' = 'md'): string {
  const id = steamAppid(card);
  if (id) return steamArtUrl(id, size === 'sm' ? 'header' : 'capsule');
  return String(card?.cover ?? '');
}

/** Hero banner art (library_hero). */
export function cardHero(card: any): string {
  const id = steamAppid(card);
  if (id) return steamArtUrl(id, 'hero');
  return String(card?.cover ?? '');
}

export function cardLogo(card: any): string {
  const id = steamAppid(card);
  return id ? steamArtUrl(id, 'logo') : '';
}
