/**
 * Card art for the store.
 *  - Mod cards: the game's own cover, darkened, behind the big white Persian word «مود».
 *    Only mods carry the big word (owner 21:19).
 *  - Everything else (games, فارسی‌ساز, tools) is plain like Steam: the item's own cover
 *    (or the related game's cover for a فارسی‌ساز with no upload of its own), no big label.
 * Signature kept for callers that still pass a row label; it is ignored now.
 */
export type CardArt = { image: string; label: string; overlay: boolean };

export function kindOverlayLabel(kind: unknown, locale: 'fa' | 'en' = 'fa'): string {
  const k = String(kind ?? '');
  if (k === 'mod') return locale === 'en' ? 'Mod' : 'مود';
  return '';
}

export function cardArt(card: any, locale: 'fa' | 'en' = 'fa', _rowLabel = ''): CardArt {
  const kind = String(card?.kind ?? '');
  const own = String(card?.cover ?? '');
    if (kind === 'mod') {
    return { image: own, label: kindOverlayLabel('mod', locale), overlay: true };
  }
  if (kind === 'localization') {
    return {
      image: own,
      label: locale === 'en' ? 'Persian localization' : 'فارسی‌ساز',
      overlay: true
    };
  }
  return { image: own, label: '', overlay: false };
}
