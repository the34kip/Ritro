/**
 * Release 106: display-only helpers for the homepage.
 *
 * 1. displayTitle: some listings arrive with camelCase or a bare colon
 *    («HollowKnight:SilkSong», «EnderLilies:Quietus of the Knights»). The stored title stays
 *    untouched; the card draws it with spaces added at camelCase boundaries and after ':'.
 * 2. genreInfo / normalizeGenres: the feed sends genre tags in mixed case and in English,
 *    which drew duplicate rows and chips («Indie» and «indie», «Action», «Adventure»).
 *    They merge case-insensitively and get one Persian name; an English tag with no known
 *    Persian name is hidden, a Persian one is kept as typed.
 */

const GENRE_ENTRIES: [string, string, string[]][] = [
  ['action', 'اکشن', ['اکشن']],
  ['adventure', 'ماجراجویی', ['ماجراجویی']],
  ['rpg', 'نقش آفرینی', ['role playing', 'role-playing', 'roleplaying', 'نقش آفرینی', 'نقش‌آفرینی']],
  ['indie', 'ایندی', ['ایندی']],
  ['metroidvania', 'مترویدوانیا', ['مترویدوانیا']],
  ['shooter', 'شوتر', ['fps', 'first person shooter', 'شوتر']],
  ['strategy', 'استراتژی', ['استراتژی']],
  ['simulation', 'شبیه سازی', ['sim', 'شبیه سازی', 'شبیه‌سازی']],
  ['horror', 'ترسناک', ['ترسناک']],
  ['puzzle', 'پازل', ['پازل']],
  ['platformer', 'پلتفرمر', ['پلتفرمر']],
  ['open world', 'جهان باز', ['جهان باز', 'جهان‌باز']],
  ['survival', 'بقا', ['بقا']],
  ['racing', 'مسابقه ای', ['مسابقه ای', 'مسابقه‌ای']],
  ['sports', 'ورزشی', ['ورزشی']],
  ['fighting', 'مبارزه ای', ['مبارزه ای', 'مبارزه‌ای']],
  ['casual', 'سرگرمی', ['سرگرمی']],
  ['sandbox', 'سندباکس', ['سندباکس']],
  ['roguelike', 'روگ لایت', ['roguelite', 'روگ لایت', 'روگ‌لایت']],
  ['visual novel', 'ویژوال ناول', ['ویژوال ناول']],
  ['stealth', 'مخفی کاری', ['مخفی کاری', 'مخفی‌کاری']],
  ['mmo', 'ام ام او', ['بازی آنلاین', 'ام ام او']],
  ['multiplayer', 'چند نفره', ['چند نفره', 'چندنفره']],
  ['singleplayer', 'تک نفره', ['single player', 'تک نفره', 'تکنفره']],
  ['story rich', 'داستان محور', ['داستان محور', 'داستان‌محور']],
  ['anime', 'انیمه', ['انیمه']],
  ['pixel graphics', 'پیکسل آرت', ['پیکسل آرت', 'پیکسل‌آرت']],
  ['music', 'موسیقی', ['موسیقی']],
  ['sci-fi', 'علمی تخیلی', ['science fiction', 'علمی تخیلی', 'علمی‌تخیلی']],
  ['fantasy', 'فانتزی', ['فانتزی']],
  ['mystery', 'معمایی', ['معمایی']],
  ['comedy', 'کمدی', ['کمدی']],
  ['arcade', 'آرکید', ['آرکید']],
  ['crafting', 'ساخت و ساز', ['ساخت و ساز', 'ساخت‌وساز']],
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
  ['early access', 'دسترسی زودهنگام', ['دسترسی زودهنگام', 'دسترسی‌زودهنگام']],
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
  ['relaxing', 'آرامش بخش', ['آرامش بخش', 'آرامش‌بخش']],
  ['dark', 'تاریک', ['تاریک']],
  ['colorful', 'رنگی', ['رنگی']],
  ['difficult', 'سخت', ['سخت']],
  ['fast-paced', 'سریع', ['سریع']],
  ['female protagonist', 'قهرمان زن', ['قهرمان زن']],
  ['multiple endings', 'پایان چندگانه', ['پایان چندگانه']],
  ['choices matter', 'انتخاب موثر', ['انتخاب موثر', 'انتخاب مؤثر']],
  ['open world games', 'جهان باز', ['جهان باز']]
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

/** Readable display title: spaces at camelCase boundaries and after ':' (stored data untouched). */
export function displayTitle(value: unknown): string {
  const raw = String(value ?? '').trim();
  if (!raw) return '';
  return raw
    .replace(/([a-z0-9])([A-Z][a-z])/g, '$1 $2')
    .replace(/([a-z0-9])([A-Z]{2,})/g, '$1 $2')
    .replace(/([A-Z]{2,})([A-Z][a-z])/g, '$1 $2')
    .replace(/\s*:\s*/g, ': ')
    .replace(/\s{2,}/g, ' ')
    .trim();
}
