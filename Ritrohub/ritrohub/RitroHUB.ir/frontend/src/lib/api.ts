// Release 120: no hard-coded API port. Server-side rendering reads API_BASE when the host sets it;
// the browser always calls its own origin (nginx or the SvelteKit /api bridge).
export const API_BASE = (typeof window === 'undefined' ? (process.env.API_BASE ?? '').trim().replace(/\/+$/, '') : '');

/** A refused request, with the wait a 429 asks for so the page can count down. */
export class ApiError extends Error {
  status: number;
  retryAfter: number;
  detail: unknown;
  /** The server's failing field name (422), when it sent one (release 50). */
  field: string;
  constructor(message: string, status = 0, retryAfter = 0, detail: unknown = null, field = '') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
    this.detail = detail;
    this.field = field;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: { ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }), ...init.headers }
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const bag = (payload as any)?.detail;
    const labels: Record<string, string> = {
      title: 'عنوان', kind: 'نوع', summary: 'خلاصه', description: 'توضیح', body: 'متن',
      companies: 'شرکت', company_name: 'شرکت', company_id: 'شرکت', download_parts: 'لینک‌های دانلود',
      editions: 'نسخه‌ها', images: 'تصاویر', tags: 'برچسب‌ها', version: 'نسخه', video_url: 'ویدیو',
      source_ids: 'سایت منبع', client_ids: 'کلاینت‌ها', game_listing_id: 'بازی', pinned_related: 'آیتم‌های پین‌شده',
      status: 'وضعیت', moderation_note: 'یادداشت', file_format: 'فرمت', file_size_label: 'حجم',
      archive_password: 'رمز فایل', requirements_min: 'سیستم مورد نیاز', requirements_recommended: 'سیستم پیشنهادی',
      url: 'لینک', name: 'نام', logo: 'لوگو', platform: 'پلتفرم', aliases: 'نام‌های دیگر',
      note: 'یادداشت', released_at: 'تاریخ انتشار', token: 'توکن', channel: 'کانال', proxy: 'پروکسی',
      template: 'قالب', enabled: 'فعال بودن', content: 'محتوا', nav: 'منو', ids: 'ترتیب',
      value: 'مقدار', label: 'عنوان', email: 'ایمیل', username: 'نام کاربری', role: 'نقش',
      approved: 'تایید', action: 'عملیات'
    };
    const arrayDetail = Array.isArray(bag)
      ? bag.map((item: any) => {
          if (typeof item === 'string') return item;
          if (!item || typeof item !== 'object') return '';
          const msg = typeof item.msg === 'string' ? item.msg.trim() : '';
          if (/[\u0600-\u06FF]/.test(msg)) return msg;
          const loc = Array.isArray(item.loc) ? item.loc : [];
          const key = String(loc[loc.length - 1] ?? '').trim();
          const field = labels[key] || key || 'فرم';
          return `مقدار «${field}» درست نیست؛ یه بار دیگه چکش کن.`;
        }).filter(Boolean).join(' ')
      : '';
    const objectMessage = bag && typeof bag === 'object' && !Array.isArray(bag) && typeof bag.message === 'string'
      ? bag.message
      : (payload && typeof (payload as any).message === 'string' ? (payload as any).message : '');
    const detail = (typeof bag === 'string' ? bag.trim() : '') || objectMessage || arrayDetail
      || `سرور جواب نداد (${response.status})`;
    const retry = Number(bag && typeof bag === 'object' ? (bag as any).retry_after : (payload as any)?.retry_after) || 0;
    const headerField = response.headers.get('X-Ritro-Field') || '';
    const bodyField = typeof (payload as any)?.field === 'string'
      ? (payload as any).field
      : (bag && typeof bag === 'object' && !Array.isArray(bag) && typeof (bag as any).field === 'string' ? (bag as any).field : '');
    throw new ApiError(detail, response.status, retry, bag ?? null, headerField || bodyField);
  }
  return payload as T;
}

/** One registry row a listing points at: a source site or a client/platform logo. */
export type ListingRef = {
  id: number; name: string; url: string; logo: string;
  /** For a client row: the edition platform its logo opens (pc, android, …). */
  platform?: string;
};

/** One edition or DLC of a listing («نسخه‌ها و DLCها»). */
export type Edition = {
  id: number; listing_id?: number;
  kind: 'edition' | 'dlc'; kind_label?: string;
  platform: string; platform_label?: string; platform_short?: string;
  title: string; version: string; size_label: string; file_format: string; notes: string;
  download_parts: { label: string; size?: string; url: string; hosted?: boolean }[]; parts_count?: number;
  /** Its own archive password; empty falls back to the listing's. */
  archive_password: string;
  is_default: boolean; sort_order?: number;
};

/** One card of the downloads directory (GET /api/downloads, /api/feed). */
export type DownloadItem = {
  id: number; slug: string; title: string; kind: string; kind_label: string;
  summary: string; description?: string; cover: string; images: string[]; tags: string[];
  /** Each tag with its registry slug, for /tags/<slug> links. */
  tag_links?: { name: string; slug: string }[];
  /** Tags waiting for staff approval; only the owner and staff see this field. */
  tags_pending?: string[];
  source_site_name: string; source_site_url: string; source_site_logo: string;
  /** Every registry source of this listing, in display order («از A، B»). */
  sources?: ListingRef[];
  /** The client/platform logos under the cover (0..6). */
  clients?: ListingRef[];
  /** Which platforms have an edition, and how many editions and DLCs there are. */
  platforms?: string[]; editions_count?: number; dlc_count?: number;
  editions?: Edition[];
  file_size_label: string; contributor_name?: string;
  /** The format token drawn next to the size: «RAR · ۲۶ مگابایت». */
  file_format?: string;
  /** The listing's video (آپارات یا یوتیوب), already resolved by the server. Empty means none. */
  video_url?: string; video_provider?: string; video_provider_label?: string; video_embed?: string;
  /** The first company of the listing, uppercased by the API («VALVE»). */
  publisher?: string;
  /** The registry company behind the listing (link to /company/<slug>). */
  company?: { id?: number | null; slug: string; name: string; logo?: string; url?: string; url_path?: string } | null;
  company_id?: number | null;
  /** The version label the publisher typed. Empty when nobody typed one. */
  version?: string;
  /** The newest patch entry's version, else the listing's own version. */
  latest_version?: string;
  /** Patch notes: how many entries and when the newest one is dated. */
  patch_count?: number;
  last_update_at?: string | null;
  download_count: number; view_count: number; parts_count?: number;
  /** Star rating as a number: the average of every 1–5 vote and how many votes there are. */
  rating_avg?: number; rating_count?: number;
  /** This account's own 1–5 vote, 0 when it has not rated the listing. */
  my_rating?: number;
  /** Saved to the library (محبوب‌ها); a separate action from the rating. */
  in_library?: boolean; favourite?: boolean;
  /** Release 102: 18+ flag — the cover stays blurred behind a «محتوای +۱۸» badge. */
  is_adult?: boolean;
  ai_made?: boolean; ai_declared?: boolean; ai_detected?: boolean;
  price_toman?: number | null; is_paid?: boolean; buy_url?: string;
  published_at?: string | null;
  /** First part: external address, or hosted flag for a site-hosted file (release 77). */
  first_part_url?: string;
  first_part_hosted?: boolean;
  /** The Steam App ID the listing was imported from (release 68); null when none. */
  steam_appid?: number | null;
  /** Release 79: the quiet Steam facts block (null/absent when the listing has no App ID). */
  steam?: SteamInfo | null;
};

/** The Steam facts block on a listing page (release 79). */
export type SteamInfo = {
  appid: number; store_url: string; available?: boolean; name?: string;
  release_date?: string; coming_soon?: boolean; is_free?: boolean;
  developers?: string[]; publishers?: string[]; genres?: string[]; categories?: string[];
  metacritic?: { score: number; url?: string } | null;
  review?: { label: string; total: number; positive: number; negative: number; percent?: number | null } | null;
};

/** One Steam lookup answer (GET /api/admin/steam/lookup?appid=…), release 68. */
export type SteamLookup = {
  ok: boolean; appid: number; store_url: string;
  name: string; summary: string; description: string; body: string; short_description: string;
  genres: string[]; categories: string[]; developers: string[]; publishers: string[];
  release_date: string; coming_soon: boolean; is_free?: boolean;
  requirements_min: string; requirements_recommended: string;
  header_image: string; capsule_image: string; capsule_imagev5: string;
  logo_url: string; cover_source_url: string; cover_candidates: string[];
};

/** The answer of the Steam apply/refresh routes: what changed, the cover and the listing. */
export type SteamApply = {
  ok: boolean; appid: number; changed: string[];
  cover_ok: boolean; cover_url: string; cover_source: string; cover_logo: boolean; cover_error: string;
  message: string; listing: DownloadItem & Record<string, any>;
};

/** Parse a Steam App ID or store link on the server and return the fields to preview. */
export function steamLookup(appid: string) {
  return api<SteamLookup>(`/api/admin/steam/lookup?appid=${encodeURIComponent(appid.trim())}`);
}

/** Fill a saved listing from Steam: empty fields, genre tags, the square cover and the app id. */
export function steamApply(listingId: number, appid: string, force = false) {
  return api<SteamApply>('/api/admin/steam/apply', {
    method: 'POST',
    body: JSON.stringify({ listing_id: listingId, appid: appid.trim(), force })
  });
}

/** Pull the Steam cover again for a listing that already has a Steam App ID. */
export function steamRefresh(listingId: number) {
  return api<SteamApply>(`/api/admin/steam/refresh/${listingId}`, { method: 'POST' });
}

/** A row of the tag registry (GET /api/tags, GET /api/tags/<slug>). */
export type TagItem = {
  id: number; name: string; slug: string; aliases: string[];
  usage_count: number; approved: boolean;
};

/** One item saved to the account's library (GET /api/account/library). */
export type LibraryItem = {
  id: number; slug: string; title: string; kind: string; kind_label: string;
  cover: string; summary: string; tags: string[];
  source_site_name: string; source_site_url: string; source_site_logo: string;
  view_count: number; download_count: number;
  rating_avg: number; rating_count: number; saved_at: string | null;
  /** Release 102: 18+ flag — the cover stays blurred behind a «محتوای +۱۸» badge. */
  is_adult?: boolean;
  ai_made?: boolean; ai_declared?: boolean; ai_detected?: boolean;
  price_toman?: number | null; is_paid?: boolean; buy_url?: string;
  publisher?: string; company?: { id?: number | null; slug: string; name: string; logo?: string; url?: string; url_path?: string } | null; company_id?: number | null;
  version?: string; latest_version?: string;
  patch_count?: number; last_update_at?: string | null;
  file_format?: string; file_size_label?: string;
};
/** Release 81: the profile / group appearance (checked on the server by app.services.profiles). */
export type ProfileAppearance = {
  avatar?: string; banner?: string; background?: string; accent?: string; bio?: string; pinned?: number[];
};
export type GroupAppearance = { logo?: string; banner?: string; background?: string; accent?: string };
export type AppearanceOptions = {
  accents: { value: string; label: string }[];
  backgrounds: { value: string; label: string }[];
  bio_max: number; pinned_max: number; pro_message?: string;
};
export type GroupPage = {
  id: number; name: string; description: string; link: string; created_at: string;
  appearance: GroupAppearance;
  members: { user_id: number; username: string; display_name: string; role: string; public_id: string }[];
  members_count: number; is_leader: boolean; can_edit: boolean; options?: AppearanceOptions;
};
/** A stored image address we are willing to draw: local /data, /assets or an https URL. */
export function safeMediaUrl(value: unknown): string {
  const text = typeof value === 'string' ? value.trim() : '';
  if (!text || /[\s"'()<>\\]/.test(text)) return '';
  if (text.startsWith('/data/') || text.startsWith('/assets/') || /^https:\/\//i.test(text)) return text;
  return '';
}

/** The site-wide background choices: a drawn preset or the owner's picture (release35). */
export type BackgroundPreset = 'plain' | 'checker' | 'dots' | 'scanlines' | 'grid' | 'glow' | 'image' | 'noise';
export const BACKGROUND_PRESET_IDS: BackgroundPreset[] = ['plain', 'checker', 'dots', 'scanlines', 'grid', 'glow', 'image', 'noise'];
export type SiteAppearance = {
  background_image?: string;
  background_opacity?: number;
  pixelated?: boolean;
  background_preset?: BackgroundPreset;
  /** Release 80: the site accent hex set by the owner in /admin/identity. Release 106: mint from the logo. */
  accent?: string;
  /** Older keys the server still carries; kept so a save never drops them. */
  [key: string]: unknown;
};
/** Release 108: the default accent is an off-white light grey (#EAEAEA), not pure white. */
export const DEFAULT_ACCENT = '#EAEAEA';
const HEX_COLOR = /^#[0-9a-fA-F]{6}$/;
/** A valid #rrggbb accent; an empty or invalid one falls back to the off-white default. */
export function resolveAccent(appearance?: SiteAppearance | null): string {
  const raw = typeof appearance?.accent === 'string' ? appearance.accent.trim() : '';
  if (!HEX_COLOR.test(raw)) return DEFAULT_ACCENT;
  const value = raw.toLowerCase();
  // Release 108: the old pure-white default (#ffffff) now reads as the off-white default,
  // so a site that never saved an accent picks up the new button colour. Any other saved
  // colour is used exactly as the owner set it.
  // Release 108 also drops the short-lived mint (#abad7c) default the owner rejected.
  return value === '#ffffff' || value === '#abad7c' || value === '#d64545' ? DEFAULT_ACCENT : value;
}
/** Black or white ink on an accent fill, chosen from its WCAG contrast. */
export function accentInk(hex: string): string {
  const raw = typeof hex === 'string' ? hex.trim().replace('#', '') : '';
  if (!/^[0-9a-fA-F]{6}$/.test(raw)) return '#000000';
  const channel = (i: number) => {
    const c = parseInt(raw.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  const luminance = 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4);
  // Black wins when (L+0.05)/0.05 >= 1.05/(L+0.05), i.e. L >= 0.179.
  return luminance >= 0.179 ? '#000000' : '#ffffff';
}
/** The filter that paints a black pixel icon in the accent ink colour. */
export function accentIconFilter(ink: string): string {
  return ink.toLowerCase() === '#000000' ? 'brightness(0)' : 'brightness(0) invert(1)';
}

export type ResolvedBackground = { preset: BackgroundPreset; image: string; opacity: number; pixelated: boolean };
/** The owner-approved pixel image that stands in while the background setting is empty. */
export const DEFAULT_BACKGROUND_IMAGE = '/assets/brand/bg-pixel-124.png';
export const DEFAULT_BACKGROUND: ResolvedBackground = { preset: 'image', image: '', opacity: 40, pixelated: true };
export function resolveBackground(appearance?: SiteAppearance | null): ResolvedBackground {
  const raw = appearance ?? {};
  const preset = BACKGROUND_PRESET_IDS.includes(raw.background_preset as BackgroundPreset)
    ? (raw.background_preset as BackgroundPreset)
    : DEFAULT_BACKGROUND.preset;
  const numeric = Number(raw.background_opacity);
  const opacity = Number.isFinite(numeric) ? Math.min(60, Math.max(0, Math.round(numeric))) : DEFAULT_BACKGROUND.opacity;
  const image = typeof raw.background_image === 'string' ? raw.background_image.trim() : '';
  const pixelated = raw.pixelated === undefined ? DEFAULT_BACKGROUND.pixelated : Boolean(raw.pixelated);
  return { preset, image, opacity, pixelated };
}
export type SiteContent = {
  brand: { name: string; tagline: string; description: string; logo: string };
  navigation: { label: string; href: string }[];
  home: { eyebrow: string; title: string; description: string; primaryCta: string; secondaryCta: string };
  footer: { description: string; motto: string };
  labels: Record<string, string>;
  ads?: { image_url: string; url: string; title?: string; text?: string; order?: number; active: boolean; published?: boolean }[];
  donation?: { url: string; label: string; enabled: boolean };
  /** Where to find Ritro and how to ask for a takedown. Empty means hidden, never a guess. */
  links?: SiteLinks;
  /** Optional e-trust badge (نماد اعتماد) in the footer; empty means the slot stays hidden. */
  trust_badge_image?: string;
  trust_badge_url?: string;
  /** Site background: preset, image, opacity (0–60%), pixelated switch and accent hex. */
  appearance?: SiteAppearance;
};

/** The public contact points, exactly as the owner typed them in /admin/identity. */
export type SiteLinks = { telegram: string; support: string; contactEmail: string };

const TELEGRAM_HOSTS = ['t.me', 'telegram.me', 'telegram.dog'];

/**
 * The three link fields, cleaned: a value that is not a real https address is dropped rather
 * than drawn. An empty string means the block stays hidden — the page never fills the gap
 * with an invented handle or a made-up address.
 */
export function siteLinks(content: SiteContent): SiteLinks {
  const raw = content.links ?? {};
  const https = (value: unknown, hosts: string[] = []): string => {
    if (typeof value !== 'string') return '';
    const text = value.trim();
    try {
      const url = new URL(text);
      if (url.protocol !== 'https:') return '';
      if (hosts.length && !hosts.includes(url.hostname.toLowerCase())) return '';
      return url.toString();
    } catch {
      return '';
    }
  };
  const email = typeof raw.contactEmail === 'string' ? raw.contactEmail.trim() : '';
  return {
    telegram: https(raw.telegram, TELEGRAM_HOSTS),
    support: https(raw.support),
    contactEmail: /^[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+$/.test(email) ? email : ''
  };
}

/** The Bale channel shown next to the Telegram link: name as written, and the channel title. */
export const BALE_CHANNEL_URL = 'https://ble.ir/Ritro';
export const BALE_CHANNEL_NAME = 'RitroPeak™';
export const BALE_CHANNEL_TITLE = 'کانال بله';

/** The Ritro Telegram bot (release 93): its page, its links and the handle shown beside them. */
export const BOT_URL = 'https://t.me/Ritro_peak_bot';
export const BOT_CHANNEL_URL = 'https://t.me/Ritro_peak';
export const BOT_CHANNEL_HANDLE = '@Ritro_peak';
export const BOT_SITE_URL = 'https://ritrohub.ir';

/** «https://t.me/ritro_peak» → «@ritro_peak»: the handle as a person writes it. */
export function telegramHandle(url: string): string {
  if (!url) return '';
  try {
    const name = new URL(url).pathname.replace(/^\/+|\/+$/g, '');
    return name ? `@${name}` : '';
  } catch {
    return '';
  }
}

/** The built-in marks the header and the footer show when no logo is set or it fails to load. */
export const HEADER_BRAND_LOGO = '/assets/brand/ritrohub-cat.webp?v=4';
export const FOOTER_BRAND_LOGO = '/assets/brand/website/ritrohub-tile-180.webp?v=4';

/**
 * The owner's uploaded brand logo as a same-origin address, or the built-in mark.
 *
 * The identity panel stores whatever the upload returned: `/data/uploads/brand/<id>.png`
 * (served on this origin by the API, or by the SvelteKit /data/uploads route), a mirrored
 * `/data/uploads/mirrored/...`, an `/assets/...` path or an https address. A value that is
 * not a clean URL falls back instead of rendering a broken <img>. Used by the header, the
 * footer and anything else that draws the brand mark (release 48).
 */
export function brandLogo(content: SiteContent | null | undefined, fallback = HEADER_BRAND_LOGO): string {
  const raw = String(content?.brand?.logo ?? '').trim();
  if (!raw || /[\s"'<>]/.test(raw)) return fallback;
  if (/^https?:\/\//i.test(raw)) return raw;
  if (raw.startsWith('/') && !raw.startsWith('//')) return raw;
  return fallback;
}

/** The footer trust badge: its picture and the page it opens, both optional. */
export function trustBadge(content: SiteContent | null | undefined): { image: string; url: string } {
  const clean = (value: unknown) => {
    const text = typeof value === 'string' ? value.trim() : '';
    if (!text || /[\s"'<>]/.test(text)) return '';
    if (/^https?:\/\//i.test(text)) return text;
    if (text.startsWith('/') && !text.startsWith('//')) return text;
    return '';
  };
  const image = clean(content?.trust_badge_image);
  const rawUrl = clean(content?.trust_badge_url);
  return { image, url: /^https?:\/\//i.test(rawUrl) ? rawUrl : '' };
}

export const defaultSiteContent: SiteContent = {
  brand: { name: 'Ritrohub', tagline: 'دنیای مود و فارسی‌ساز', description: 'یه جای مستقل برای پیدا کردن و دانلود بازی، مود و فارسی‌ساز.', logo: '/assets/brand/website/ritrohub-tile-512.webp?v=4' },
  navigation: [
    { label: 'خانه', href: '/' }, { label: 'دانلود‌ها', href: '/downloads' }, { label: 'برچسب‌ها', href: '/tags' },
    { label: 'راهنما', href: '/guides' }, { label: 'ربات', href: '/bot' }, { label: 'پشتیبانی', href: '/support' },
    { label: 'دربارهٔ ریتروهاب', href: '/about' }, { label: 'قوانین', href: '/rules' }, { label: 'افزودن مود', href: '/submit' }
  ],
  home: { eyebrow: 'RITRO / GAMING ECOSYSTEM', title: 'دنیای بازی‌هات رو\nبه زبون خودت ببین.', description: 'بازی، مود و فارسی‌ساز از سایت‌های مختلف، همه یه جا؛ پیدا کن و دانلود کن.', primaryCta: 'دیدن دانلود‌ها', secondaryCta: 'Ritro چیه؟' },
  footer: { description: 'یه جای مستقل برای پیدا کردن و دانلود بازی، مود و فارسی‌ساز.', motto: 'منبع هر مطلب رو نشون بده؛ قبل از انتشار بررسی‌اش کن.' },
  labels: { downloads: 'دانلود‌ها', featured: 'پیشنهادی', games: 'بازی‌ها', mods: 'مود‌ها' },
  ads: [],
  donation: { url: 'https://donito.me/ritro', label: 'حمایت از ریترو', enabled: true },
  links: { telegram: 'https://t.me/ritro_peak', support: '', contactEmail: '' },
  trust_badge_image: '',
  trust_badge_url: '',
  appearance: { background_image: '', background_opacity: 40, pixelated: true, background_preset: 'image', accent: '#EAEAEA' }
};

/** One card of the homepage discovery feed (GET /api/feed). */
export type FeedCard = {
  id: number; slug: string; title: string; kind: string; kind_label: string;
  cover: string; tags: string[]; view_count: number; download_count: number;
  /** The star rating: average 0–5 and how many votes it is made of. */
  rating_avg: number; rating_count: number;
  /** Saved to the library (محبوب‌ها). */
  in_library: boolean; favourite: boolean; published_at: string | null;
  /** Release 102: 18+ flag — the cover stays blurred behind a «محتوای +۱۸» badge. */
  is_adult?: boolean;
  ai_made?: boolean; ai_declared?: boolean; ai_detected?: boolean;
  price_toman?: number | null; is_paid?: boolean; buy_url?: string;
  source_id: number | null; source_site_name: string; source_site_url: string;
  source_site_logo: string; source_from_registry: boolean;
  /** The registry sources of this card, and the client logos under its cover. */
  sources?: ListingRef[]; clients?: ListingRef[];
  platforms?: string[]; editions_count?: number; dlc_count?: number;
  /** The mock-like card header: publisher caps, company link, version label, patch-notes summary. */
  publisher?: string; company?: { id?: number | null; slug: string; name: string; logo?: string; url?: string; url_path?: string } | null; company_id?: number | null;
  version?: string; latest_version?: string;
  patch_count?: number; last_update_at?: string | null;
  file_format?: string; file_size_label?: string;
  /** The game this mod/فارسی‌ساز/ابزار is for (small card block), or null. */
  related_game?: GameRef | null; game_listing_id?: number | null;
  steam_rank?: number | null;
};
/** One horizontal homepage row built from the feed + Steam lists (release 79). */
export type FeedRow = {
  key: string; title: string; eyebrow?: string; more_href: string; items: FeedCard[];
};
export type GameRef = { id: number; slug: string; title: string; kind?: string; url: string; cover?: string; summary?: string; version?: string; is_adult?: boolean };
/** A popular localization group: one tag, its listings and up to three covers. */
export type FeedGroup = { tag: string; count: number; covers: string[] };
export type Feed = {
  sections: {
    new_items: FeedCard[]; top_games: FeedCard[]; top_mods: FeedCard[];
    for_you_games: FeedCard[]; for_you_mods: FeedCard[]; new_items_row: FeedCard[];
    localizations: FeedCard[]; tools: FeedCard[]; localization_groups: FeedGroup[];
  };
  /** Release 79: up to 30 Steam-style rows (empty/absent on an older server). */
  rows?: FeedRow[];
  /** Release 105: the homepage's Steam-store-shaped lists and real filter counts. */
  newest?: FeedCard[];
  popular?: FeedCard[];
  genre_rows?: FeedRow[];
  collections?: { tag: string; count: number; covers: string[] }[];
  kinds?: { kind: string; label: string; count: number }[];
  genres?: { tag: string; count: number }[];
  total?: number;
  /** Release 101: «بازی‌های برتر» - up to 8 ranked top picks across kinds (replaces hero). */
  top_picks?: (FeedCard & { rank?: number })[];
  tags: { tag: string; slug?: string; count: number }[];
  personalised: boolean;
  signed_in: boolean;
  counts: { favourites: number; library: number; new_items: number };
};
/** A row of the registry: a source site, or a client/platform logo. */
export type SourceSite = {
  id: number; name: string; url: string; logo: string;
  /** 'source' (a download site) or 'client' (Steam, Epic, Windows, Android, …). */
  kind?: 'source' | 'client';
  /** For a client row: the edition platform its logo opens. */
  platform?: string;
  sort_order?: number; is_active?: boolean; listings?: number;
};

/** One entry of a listing's update feed («اخبار و تغییرات»). */
export type PatchEntry = {
  id: number; listing_id: number; version: string; title: string; body: string;
  /** The date the publisher gave the entry, ISO; null when they gave none. */
  released_at: string | null;
  /** What the feed writes on the side: released_at, else when it was written. */
  shown_at: string | null;
  created_at: string | null; updated_at: string | null;
};

/** Everything a listing card can draw; a feed row, a grid tile and a library item all fit. */
export type TileItem = {
  id: number; slug: string; title: string; kind?: string; kind_label?: string;
  cover?: string; summary?: string; tags?: string[];
  source_site_name?: string; source_site_url?: string; source_site_logo?: string;
  sources?: ListingRef[]; clients?: ListingRef[];
  platforms?: string[]; editions_count?: number; dlc_count?: number;
  publisher?: string; version?: string; latest_version?: string;
  patch_count?: number; last_update_at?: string | null;
  rating_avg?: number; rating_count?: number;
  view_count?: number; download_count?: number;
  in_library?: boolean; favourite?: boolean;
  file_format?: string; file_size_label?: string;
  related_game?: GameRef | null; game_listing_id?: number | null;
};
