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
 *
 * SteamGridDB fallback (cdn2.steamgriddb.com) fills slots where Steam has no
 * native asset: picked through the SteamGridDB API v2 by Steam App ID
 * (static only, English preferred, matching dimensions: hero 1920x620 or
 * 3840x1240, grid 600x900 cover, grid 920x430 capsule, transparent logo).
 * The appid -> slot map mirrors ops/steamart_sgdb.json; DLC appids with no
 * SteamGridDB entry use the base game's art (381840, 3796990).
 */
export const STEAM_CDN = 'https://shared.steamstatic.com/store_item_assets/steam/apps';
export const RITRO_IMG = STEAM_CDN;
export const SGDB_CDN = 'https://cdn2.steamgriddb.com';
/** Ritro media host: a new game's main cover art is uploaded here and stored on the listing. */
export const MEDIA_CDN = 'https://media.cypressgames.ir';

export function isMediaArt(url: string): boolean {
  const value = String(url || '').trim();
  if (!value) return false;
  try {
    return new URL(value, 'https://ritrohub.ir').hostname.toLowerCase() === 'media.cypressgames.ir';
  } catch {
    return false;
  }
}

export type SteamArtType = 'cover' | 'capsule' | 'header' | 'hero' | 'logo' | 'logotype' | 'gallery';
export type SgdbSlot = 'cover' | 'capsule' | 'hero' | 'logo';

/** Direct SteamGridDB CDN image URLs for slots Steam has no art for. */
export const SGDB_FALLBACK: Record<string, Partial<Record<SgdbSlot, string>>> = {
  '6900': { capsule: 'https://cdn2.steamgriddb.com/grid/d6d0e2580fc6082a70b4fdb3fe54269f.jpg' },
  '2129530': { capsule: 'https://cdn2.steamgriddb.com/grid/18eeeff30c1953e8c8e16faddd92e78b.png' },
  '3241660': { capsule: 'https://cdn2.steamgriddb.com/grid/303066e1eee874d633d89ccf8e369567.png' },
  '381840': {
    cover: 'https://cdn2.steamgriddb.com/grid/58032b54074c012eb5e20efeb51b93f5.png',
    hero: 'https://cdn2.steamgriddb.com/hero/4e9e522510b41cda61ce6460b460fec3.jpg',
    logo: 'https://cdn2.steamgriddb.com/logo/65a579da11fa712149bca347ecfcb208.png',
  },
  '3654560': {
    cover: 'https://cdn2.steamgriddb.com/grid/ff4bf2b35971ab9136bf25f3419b9029.png',
    capsule: 'https://cdn2.steamgriddb.com/grid/c1ae7f65d560a6cba5a0f6675e1c320e.png',
    logo: 'https://cdn2.steamgriddb.com/logo/966042b001f36180eac8e8bc2563ad35.png',
  },
  '3768760': {
    cover: 'https://cdn2.steamgriddb.com/grid/9cd0f2a7c17876d6721916f09bce496c.png',
    capsule: 'https://cdn2.steamgriddb.com/grid/500d8e241f646daf35ff245bf885dc3b.png',
    logo: 'https://cdn2.steamgriddb.com/logo/c764eb5714114e3eb470cd04f3873b86.png',
  },
  '3796990': {
    cover: 'https://cdn2.steamgriddb.com/grid/aa33aa6a2cd88547835c1b97ee11b249.png',
    capsule: 'https://cdn2.steamgriddb.com/grid/7066a3df18889c56483516d1a949f311.png',
    hero: 'https://cdn2.steamgriddb.com/hero/309f9c1587ee1d24ef7a40ed71003aad.png',
    logo: 'https://cdn2.steamgriddb.com/logo/69119d4f2670e411071c9cb8d7d01b27.png',
  },
  '4084710': {
    cover: 'https://cdn2.steamgriddb.com/grid/2e3af7de74a212d3499169b9e326109d.png',
    capsule: 'https://cdn2.steamgriddb.com/grid/2ace13134c6340b40fa8fc24c949c584.jpg',
    hero: 'https://cdn2.steamgriddb.com/hero/5552bc53a9d05ca5b28c8b1077d0c3f4.jpg',
    logo: 'https://cdn2.steamgriddb.com/logo/1104d61c6ad1a0f71e795bbf74c9b0ca.png',
  },
  '4150720': {
    cover: 'https://cdn2.steamgriddb.com/grid/09cfd1b4216add661c6527bf49e062bc.png',
    capsule: 'https://cdn2.steamgriddb.com/grid/6d7a30ebd8e19133b0a0da064bf563c2.png',
    hero: 'https://cdn2.steamgriddb.com/hero/41330960426a6e34becad53ed1d49fbf.png',
    logo: 'https://cdn2.steamgriddb.com/logo/1f01d77384514bb195e42952ab4a1ee7.png',
  },
};

export function steamAppid(value: any): string {
  const raw = value?.steam_appid ?? value?.steam?.appid ?? value?.steam?.app_id ?? '';
  return String(raw ?? '').replace(/\D/g, '');
}

export function steamArtUrl(appid: string, type: SteamArtType, n = 1): string {
  const id = String(appid || '').replace(/\D/g, '');
  if (!id) return '';
  const slot = (type === 'logotype' ? 'logo' : type) as SgdbSlot;
  const fallback = SGDB_FALLBACK[id]?.[slot];
  if (fallback) return fallback;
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

/** Portrait art for cards: media-host main art stored on the listing first, direct Steam cover as fallback. */
export function cardCover(card: any): string {
  const id = steamAppid(card);
  const direct = String(card?.cover ?? '');
  if (isMediaArt(direct)) return direct;
  const fallback = id ? SGDB_FALLBACK[id]?.cover : '';
  if (fallback) return fallback;
  if (direct.includes('steamstatic.com')) return direct;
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
