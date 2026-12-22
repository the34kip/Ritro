/**
 * Release 102: the 18+ content display preference.
 *
 * Off by default for everyone — a visitor (or a reviewer) never sees an adult picture
 * unblurred until they turn it on. The switch lives in account settings and is stored in
 * localStorage under one key; the adult cards read it reactively.
 *
 * A listing flagged `is_adult` draws its cover blurred behind a «محتوای +۱۸» badge. Without
 * the setting on, the first click on that cover reveals just that picture (the link is not
 * followed); the second click opens the listing as usual. With the setting on, pictures are
 * drawn normally with the same badge as a quiet marker.
 */
const STORAGE_KEY = 'ritro_show_adult';

export const adultPref = $state<{ showAdult: boolean; loaded: boolean }>({
  showAdult: false,
  loaded: false
});

/** Images the visitor revealed one at a time in this session, keyed by their address. */
export const adultRevealed = $state<Record<string, boolean>>({});

export function initAdultPref(): void {
  if (typeof window === 'undefined' || adultPref.loaded) return;
  try {
    adultPref.showAdult = window.localStorage.getItem(STORAGE_KEY) === '1';
  } catch {
    adultPref.showAdult = false;
  }
  adultPref.loaded = true;
}

export function setShowAdult(value: boolean): void {
  adultPref.showAdult = Boolean(value);
  adultPref.loaded = true;
  if (typeof window === 'undefined') return;
  try {
    if (value) window.localStorage.setItem(STORAGE_KEY, '1');
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable (private mode): the choice still holds for this page */
  }
}

/** True when this picture must stay blurred behind the badge right now. */
export function revealAdult(src: unknown): void {
  adultRevealed[String(src ?? '')] = true;
}

export function adultBlurred(isAdult: unknown, src: unknown): boolean {
  if (!isAdult) return false;
  if (adultPref.showAdult) return false;
  return !adultRevealed[String(src ?? '')];
}

/**
 * Click handler for a blurred cover inside a link: the first click only reveals the
 * picture (no navigation). Returns true when it swallowed the click.
 */
export function adultClickReveal(isAdult: unknown, src: unknown, event: Event): boolean {
  if (!adultBlurred(isAdult, src)) return false;
  event.preventDefault();
  event.stopPropagation();
  adultRevealed[String(src ?? '')] = true;
  return true;
}
