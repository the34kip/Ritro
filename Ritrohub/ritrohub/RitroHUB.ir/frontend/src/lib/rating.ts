/**
 * One place for turning a listing's stored rating into what the site shows.
 *
 * The API sends the same number to every page (feed card, listing list, listing detail):
 * the average of the 1–5 votes, rounded to two decimals. The homepage used to draw its own
 * star glyph and its own number from that value while the game page used StarRating, so
 * the two could disagree on the artwork, the rounding and the filled stars. Every display
 * now goes through these helpers instead.
 */

/** Clamp the stored average to the 0–5 range the stars can draw. */
export function ratingValue(value: unknown): number {
  const number = Number(value ?? 0);
  if (!Number.isFinite(number) || number <= 0) return 0;
  return Math.min(5, number);
}

/** The average as a number rounded to one decimal, exactly as every surface prints it. */
export function ratingOneDecimal(value: unknown): number {
  return Math.round(ratingValue(value) * 10) / 10;
}

/** Persian (or English) digits, always one decimal: 4.25 reads ۴٫۳. */
export function ratingLabel(value: unknown, locale = 'fa'): string {
  const rounded = ratingOneDecimal(value);
  return rounded.toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1
  });
}

/** The card variant's plain Latin number, the way the owner's mock shows it (4.2, 4). */
export function ratingCardLabel(value: unknown): string {
  const rounded = ratingOneDecimal(value);
  return rounded.toFixed(1).replace(/\.0$/, '');
}

/** How many of the five stars are filled; whole stars, nearest to the average. */
export function ratingFilled(value: unknown): number {
  const number = ratingValue(value);
  if (number <= 0) return 0;
  return Math.min(5, Math.max(1, Math.round(number)));
}
