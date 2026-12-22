/**
 * Deterministic stand-ins, used only where a real picture is missing.
 *
 * Nothing here invents a brand: a listing with no cover gets its own initial on a colour
 * picked from a fixed palette by hashing the title, so the same listing always gets the same
 * tile and two neighbours rarely collide. A source with no stored logo keeps the plain
 * initial: the card never asks another site's origin for a favicon (release 75).
 */

/**
 * The placeholder tile is the off-white of the palette, never a colour of its own: the
 * owner locked the page to black, white and one off-white, so a missing cover is a bone
 * square with the listing's initial in black. There is no tone palette any more.
 */
export function toneFor(_title: string): string {
  return 'var(--bone)';
}

/** One or two characters for the placeholder tile: the first letter of the title. */
export function initialFor(title: string): string {
  const text = String(title ?? '').trim();
  if (!text) return '?';
  const first = Array.from(text)[0] ?? '?';
  return first.toUpperCase();
}
