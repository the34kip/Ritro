/**
 * Card art for the store: dusty cover behind a big white Persian word.
 *  - Persian localization cards: the uploader's own image if they gave one,
 *    otherwise the game's own cover; label «فارسی‌ساز».
 *  - Mod cards: the game's own cover; label «مود».
 *  - Genre/style rows can pass a row label for games (the style name).
 * The overlay stays matte, square and readable (Sorena bold, white, dark scrim).
 */
export type CardArt = { image: string; label: string; overlay: boolean };

export function kindOverlayLabel(kind: unknown, locale: 'fa' | 'en' = 'fa'): string {
  const k = String(kind ?? '');
  if (k === 'localization') return locale === 'en' ? 'Persian localization' : 'فارسی‌ساز';
  if (k === 'mod') return locale === 'en' ? 'Mod' : 'مود';
  return '';
}

export function cardArt(card: any, locale: 'fa' | 'en' = 'fa', rowLabel = ''): CardArt {
  const kind = String(card?.kind ?? '');
  const own = String(card?.cover ?? '');
  const game = String(card?.related_game?.cover ?? '');
  if (kind === 'localization') {
    return { image: own || game, label: kindOverlayLabel(kind, locale), overlay: true };
  }
  if (kind === 'mod') {
    return { image: game || own, label: kindOverlayLabel(kind, locale), overlay: true };
  }
  if (rowLabel) {
    return { image: own || game, label: rowLabel, overlay: true };
  }
  return { image: own, label: '', overlay: false };
}
