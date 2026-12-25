/**
 * Card art for the store.
 *  - Mod cards: the game's own 2:3 Steam cover, darkened, behind the big white Persian «مود».
 *  - Everything else reads the item's portrait cover: for a Steam App ID that is the
 *    library_600x900 cover on ritro-images (covers/steam/<appid>.webp), never a hero or
 *    screenshot; otherwise the stored cover.
 */
import { cardCover } from './steamArt';
export type CardArt = { image: string; label: string; overlay: boolean };

export function kindOverlayLabel(kind: unknown, locale: 'fa' | 'en' = 'fa'): string {
  const k = String(kind ?? '');
  if (k === 'mod') return locale === 'en' ? 'Mod' : 'مود';
  return '';
}

export function cardArt(card: any, locale: 'fa' | 'en' = 'fa', _rowLabel = ''): CardArt {
  const kind = String(card?.kind ?? '');
  const own = cardCover(card) || String(card?.cover ?? '');
  if (kind === 'mod') {
    return { image: own, label: kindOverlayLabel('mod', locale), overlay: true };
  }
  if (kind === 'localization') {
    return {
      image: own,
      label: locale === 'en' ? 'Persian localization' : 'فارسی ساز',
      overlay: true
    };
  }
  return { image: own, label: '', overlay: false };
}
