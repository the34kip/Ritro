/**
 * Display-only helpers for the homepage and cards.
 *
 * 1. displayTitle: some listings arrive with camelCase or a bare colon
 *    ("HollowKnight:SilkSong", "FireWatch"). The stored title stays untouched; the card
 *    draws it with spaces added at camelCase boundaries and after ':', while dotted
 *    acronyms ("R.E.P.O") stay unspaced.
 * 2. normalizeSize: one size wording for every card ("1.54gb - 1.70gb" ->
 *    "۱.۵۴ تا ۱.۷۰ گیگابایت", "2.8 گیگا بایت" -> "۲.۸ گیگابایت") with Persian digits.
 * 3. genreInfo / normalizeGenres: the feed sends genre tags in mixed case and in English,
 *    which drew duplicate rows and chips ("Indie" and "indie", "Action", "Adventure").
 *    They merge case-insensitively and get one Persian name; an English tag with no known
 *    Persian name is hidden, a Persian one is kept as typed.
 */

const GENRE_ENTRIES: [string, string, string[]][] = [
  ['action', 'اکشن', ['اکشن']],
  ['adventure', 'ماجراجویی', ['ماجرایی', 'ماجراجویی']],
  ['rpg', 'نقش آفرینی', ['role playing', 'role-playing', 'roleplaying', 'نقش آفرینی', 'نقشآفرینی']],
  ['indie', 'ایندی', ['ایندی']],
  ['metroidvania', 'مترویدوانیا', ['مترویدوانیا']],
  ['shooter', 'شوتر', ['fps', 'first person shooter', 'شوتر']],
  ['strategy', 'استراتژی', ['استراتژی']],
  ['simulation', 'شبیه سازی', ['sim', 'شبیه سازی', 'شبیهسازی']],
  ['horror', 'ترسناک', ['ترسناک']],
  ['puzzle', 'پازل', ['پازل']],
  ['platformer', 'پلتفرمر', ['پلتفرمر']],
  ['open world', 'جهان باز', ['جهان باز', 'جهانباز', 'open world games']],
  ['survival', 'بقا', ['بقا']],
  ['racing', 'مسابقه ای', ['مسابقه ای', 'مسابقهای']],
  ['sports', 'ورزشی', ['ورزشی']],
  ['fighting', 'مبارزه ای', ['مبارزه ای', 'مبارزهای']],
  ['casual', 'سرگرمی', ['سرگرمی']],
  ['sandbox', 'سندباکس', ['سندباکس']],
  ['roguelike', 'روگ لایت', ['roguelite', 'روگ لایت', 'روگلایت']],
  ['visual novel', 'ویژوال ناول', ['ویژوال ناول']],
  ['stealth', 'مخفی کاری', ['مخفی کاری', 'مخفی'])Integrity, ['مخفی کاری', 'مخفی']],
  ['mmo', 'ام ام او', ['بازی آنلاین', 'ام ام او']],
  ['multiplayer', 'چند نفره', ['چند نفره', 'چندنفره']],
  ['singleplayer', 'تک نفره', ['single player', 'تک نفره', 'تکنفره']],
  ['story rich', 'داستان محور', ['داستان محور', 'داستانمحور']],
  ['anime', 'انیمه', ['انیمه']],
  ['pixel graphics', 'پیکسل آرت', ['پیکسل آرت', 'پیکسلآرت']],
  ['music', 'موسیقی', ['موسیقی']],
  ['sci-fi', 'علمی تخیلی', ['science fiction', 'علمی تخیلی', 'علمیتخیلی']],
  ['fantasy', 'فانتزی', ['فانتزی']],
  ['mystery', 'معمایی', ['معمایی']],
  ['comedy', 'کمدی', ['کمدی']],
  ['arcade', 'آرکید', ['آرکید']],
  ['crafting', 'ساخت و ساز', ['ساخت و ساز', 'ساختوساز']],
  ['exploration', 'اکتشاف', ['اکتشاف']],
  ['pvp', 'جی پی پی', ['pv p', 'جی وی پی']],
  ['zombie', 'زامبی', ['زامبی']],
  ['cyberpunk', 'سایبرپانک', ['سایبرپانک']],
  ['western', 'وسترن', ['وسترن']],
  ['military', 'نظامی', ['نظامی']],
  ['physics', 'فیزیک', ['فیزیک']],
  ['detective', 'کارآگاهی', ['کارآگاهی']],
  ['card game', 'بازی کارتی', ['بازی کارتی', 'کارتی']],
  ['gore', 'خونین', ['خونین']],
  ['violence', 'خشونت', ['خشونت']],
  ['mature', 'بزرگسال', ['بزرگسال']],
  ['early access', 'دسترسی زودهنگام', ['دسترسی زودهنگام', 'دسترسیزودهنگام']],
  ['free to play', 'رایگان', ['رایگان']],
  ['story', 'داستانی', ['داستانی']],
  ['dungeon crawler', 'دانجن کرالر', ['دانجن کرالر']],
  ['souls-like', 'سولزلایک', ['soulslike', 'سولزلایک', 'سولز لایک']],
  ['hack and slash', 'هک اند اسلش', ['هک اند اسلش']],
  ['beat em up', 'بیت ام آپ', ['بیت ام آپ']],
  ['tower defense', 'تاور دیفنس', ['تاور دیفنس']],
  ['turn based', 'نوبتی', ['نوبتی']],
  ['real time', 'زمان واقعی', ['زمان واقعی']],
  ['atmospheric', 'جوی', ['جوی']],
  ['funny', 'طنز', ['طنز']],
  ['cute', 'بامزه', ['بامزه']],
  ['relaxing', 'آرامش بخش', ['آرامش بخش', 'آرامشبخش']],
  ['dark', 'تاریک', ['تاریک']],
  ['colorful', 'رنگی', ['رنگی']],
  ['difficult', 'سخت', ['سخت']],
  ['fast-paced', 'سریع', ['سریع']],
  ['female protagonist', 'قهرمان زن', ['قهرمان زن']],
  ['multiple endings', 'پایان چندگانه', ['پایان چندگانه']],
  ['choices matter', 'انتخاب موثر', ['انتخاب موثر', 'انتخاب مؤثر']]
];

function fold(value: unknown): string {
  return String(value ?? '')
    .replace(/[\u200c\u200e\u200f]/g, ' ')
    .replace(/ي/g, 'ی')
    .replace(/ك/g, 'ک')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();
}

type GenreEntry = { key: string; label: string };
const GENRE_LOOKUP = new Map<string, GenreEntry>();
for (const [key, label, aliases] of GENRE_ENTRIES) {
  const entry = { key, label };
  for (const alias of [key, label, ...aliases]) {
    const folded = fold(alias);
    if (folded && !GENRE_LOOKUP.has(folded)) GENRE_LOOKUP.set(folded, entry);
  }
}

const PERSIAN_TEXT = /[\u0600-\u06FF]/;

/** The Persian name and canonical key of a genre tag, or null for an unknown English tag. */
export function genreInfo(tag: unknown): GenreEntry | null {
  const raw = String(tag ?? '').trim();
  if (!raw) return null;
  const folded = fold(raw);
  const known = GENRE_LOOKUP.get(folded);
  if (known) return known;
  if (PERSIAN_TEXT.test(raw)) return { key: folded.replace(/[^a-z0-9\u0600-\u06ff ]+/g, ' ').trim() || folded, label: raw };
  return null;
}

export type GenreChip = { tag: string; value: string; key: string; count: number };

/** Merge case-insensitive duplicates, sum their counts and keep only named Persian genres. */
export function normalizeGenres(items: { tag?: unknown; count?: number }[] | null | undefined): GenreChip[] {
  const out: GenreChip[] = [];
  const index = new Map<string, number>();
  for (const item of Array.isArray(items) ? items : []) {
    const info = genreInfo(item?.tag);
    if (!info) continue;
    const count = Number(item?.count || 0);
    const at = index.get(info.key);
    if (at === undefined) {
      index.set(info.key, out.length);
      out.push({ tag: info.label, value: String(item?.tag ?? '').trim(), key: info.key, count });
    } else {
      out[at].count += count;
    }
  }
  return out;
}

/** Readable display title: spaces at camelCase boundaries and after ':' (stored data untouched).
 *  Dotted acronyms stay unspaced ("R.E.P.O"), and the known one-word title "Silksong" keeps
 *  its spelling after the camel split ("HollowKnight:SilkSong" -> "Hollow Knight: Silksong"). */
export function displayTitle(value: unknown): string {
  let raw = String(value ?? '').trim();
  if (!raw) return '';
  // Tighten a spaced dotted acronym ("R. E. P. O" -> "R.E.P.O") without touching "R.E.P.O".
  raw = raw.replace(/(^|[^A-Za-z])([A-Za-z](?:\s*\.\s*[A-Za-z]){1,}\.?)/g,
    (_match, lead, token) => lead + token.replace(/\s*\.\s*/g, '.'));
  raw = raw
    .replace(/([a-z0-9])([A-Z][a-z])/g, '$1 $2')
    .replace(/([a-z0-9])([A-Z]{2,})/g, '$1 $2')
    .replace(/([A-Z]{2,})([A-Z][a-z])/g, '$1 $2')
    .replace(/\s*:\s*/g, ': ')
    .replace(/\s{2,}/g, ' ')
    .trim();
  raw = raw.replace(/\bSilk Song\b/g, 'Silksong');
  return raw;
}

const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹';

function toLatinDigits(value: string): string {
  return value
    .replace(/[۰-۹]/g, (d) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)));
}

function faDigits(value: string): string {
  return toLatinDigits(value).replace(/\d/g, (d) => FA_DIGITS[Number(d)]).replace(/٫/g, '.');
}

function sizeUnit(raw: string): string {
  const unit = raw.trim().toLowerCase();
  if (!unit) return '';
  if (/^(gb|gigabyte|gigabytes|گیگا\s*بایت|گیگابایت|گیگ)$/.test(unit)) return 'گیگابایت';
  if (/^(mb|megabyte|megabytes|مگا\s*بایت|مگابایت|مگ)$/.test(unit)) return 'مگابایت';
  if (/^(kb|kilobyte|kilobytes|کیلوبایت|کیلو)$/.test(unit)) return 'کیلوبایت';
  if (/^(tb|terabyte|terabytes|ترابایت|ترا)$/.test(unit)) return 'ترابایت';
  return raw.trim();
}

/** «1.54gb - 1.70gb» / «2.8 گیگا بایت» -> «۱.۵۴ تا ۱.۷۰ گیگابایت» / «۲.۸ گیگابایت». */
export function normalizeSize(raw: unknown): string {
  const text = String(raw ?? '').replace(/[\u200c\u00a0]/g, ' ').replace(/,/g, '.').replace(/\s+/g, ' ').trim();
  if (!text) return '';
  const range = text.match(/^([0-9۰-۹٠-٩]+(?:\.[0-9۰-۹٠-٩]+)?)\s*([A-Za-z\u0600-\u06FF ]*)?\s*(?:-|–|—|to|تا)\s*([0-9۰-۹٠-٩]+(?:\.[0-9۰-۹٠-٩]+)?)\s*([A-Za-z\u0600-\u06FF ]*)?$/i);
  if (range) {
    const unit = sizeUnit(range[4] || range[2] || '');
    return `${faDigits(range[1])} تا ${faDigits(range[3])}${unit ? ' ' + unit : ''}`;
  }
  const single = text.match(/^([0-9۰-۹٠-٩]+(?:\.[0-9۰-۹٠-٩]+)?)\s*([A-Za-z\u0600-\u06FF ]*)$/);
  if (single) {
    const unit = sizeUnit(single[2] || '');
    return `${faDigits(single[1])}${unit ? ' ' + unit : ''}`;
  }
  return faDigits(text);
}
