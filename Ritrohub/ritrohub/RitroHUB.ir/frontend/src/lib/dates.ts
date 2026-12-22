/**
 * Persian (Jalali) dates with an explicit timezone.
 *
 * The site is read in Iran, so every displayed date is formatted in Asia/Tehran on both the
 * server (SSR) and the browser. Without the explicit zone the server's TZ would decide the day
 * and a date near midnight could render differently on the server and after hydration.
 */
export const SITE_TIME_ZONE = 'Asia/Tehran';

export function faDate(
  value: string | number | Date | null | undefined,
  options: Intl.DateTimeFormatOptions = {}
): string {
  if (value === null || value === undefined || value === '') return '';
  const when = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(when.getTime())) return '';
  return when.toLocaleDateString('fa-IR', { timeZone: SITE_TIME_ZONE, ...options });
}
