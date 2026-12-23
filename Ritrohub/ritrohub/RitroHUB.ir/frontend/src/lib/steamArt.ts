/**
 * Steam art slots. Direct Steam CDN links per App ID (owner 17:17):
 * every slot uses Steam's own asset URL, never a mirrored copy.
 *  - cover:    library_600x900_2x.jpg (2:3 portrait cards/library)
 *  - capsule:  capsule_616x353.jpg (big horizontal)
 *  - header:   header.jpg (460x215 small horizontal)
 *  - hero:     library_hero_2x.jpg (hero banners)
 *  - logo:     logo.png (transparent game logo)
 *  - logotype: logo.png wordmark slot
 *  - gallery:  screenshots come from the listing's direct Steam assets
 * Point-shop backgrounds stay separate and never use these slots.
 */
export const STEAM_CDN = 'https://shared.steamstatic.com/store_item_assets/steam/apps';
export const RITRO_IMG = STEAM_CDN;
export type SteamArtType = 'cover' | 'capsule' | 'header' | 'hero' | 'logo' | 'logotype' | 'gallery';

export function steamAppid(value: any): string {
  const raw = value?.steam_appid ?? value?.steam?.appid ?? value?.steam?.app_id ?? '';
  return String(raw ?? '').replace(/\D/g, '');
}

export function steamArtUrl(appid: string, type: SteamArtType, n = 1): string {
  const id = String(appid || '').replace(/\D/g, '');
  if (!id) return '';
  switch (type) {
    case 'cover': return `${STEAM_CDN}/${id}/library_600x900_2x.jpg`;
    case 'capsule': return `${STEAM_CDN}/${id}/capsule_616x353.jpg`;
    case 'header': return `${STEAM_CDN}/${id}/header.jpg`;
    case 'hero': return `${STEAM_CDN}/${id}/library_hero_2x.jpg`;
    case 'logo': return `${STEAM_CDN}/${id}/logo.png`;
    case 'logotype': return `${STEAM_CDN}/${id}/logo.png`;
    case 'gallery': return '';
    default: return '';
  }
}

/** Portrait art for cards: direct Steam cover by App ID, else the listing cover (also direct Steam). */
export function cardCover(card: any): string {
  const direct = String(card?.cover ?? '');
  if (direct.includes('steamstatic.com')) return direct;
  const id = steamAppid(card);
  return id ? steamArtUrl(id, 'cover') : direct;
}

/** Wide horizontal art: big wide tiles use capsule, small ones the 460x215 header. */
export function cardWide(card: any, size: 'sm' | 'md' | 'lg' = 'md'): string {
  const id = steamAppid(card);
  if (id) return steamArtUrl(id, size === 'sm' ? 'header' : 'capsule');
  return String(card?.cover ?? '');
}

/** Hero banner art (direct Steam library_hero). */
export function cardHero(card: any): string {
  const id = steamAppid(card);
  if (id) return steamArtUrl(id, 'hero');
  return String(card?.cover ?? '');
}

export function cardLogo(card: any): string {
  const id = steamAppid(card);
  return id ? steamArtUrl(id, 'logo') : '';
}
