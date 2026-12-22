/**
 * Video links — آپارات and یوتیوب only.
 *
 * The server is the authority (app/services/video.py) and every listing that has a video
 * arrives with `video_provider` and `video_embed` already resolved. This module mirrors the
 * same whitelist for two places that cannot wait for a round trip: inline feedback in the
 * admin form («فقط لینک آپارات یا یوتیوب قبول می‌شه») and the preview note under the
 * comment box. It never embeds anything on its own.
 */
export type VideoProvider = 'aparat' | 'youtube';

export type ResolvedVideo = {
  url: string;
  provider: VideoProvider;
  providerLabel: string;
  embed: string;
  videoId: string;
};

export const PROVIDER_LABELS: Record<VideoProvider, string> = {
  aparat: 'آپارات',
  youtube: 'یوتیوب'
};

const APARAT_HOSTS = ['aparat.com', 'www.aparat.com', 'm.aparat.com'];
const YOUTUBE_HOSTS = ['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com',
  'youtube-nocookie.com', 'www.youtube-nocookie.com'];
const SHORT_HOSTS = ['youtu.be', 'www.youtu.be'];

const APARAT_HASH = /^[A-Za-z0-9]{4,32}$/;
const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;
const VIDEO_EXTENSIONS = ['.mp4', '.webm', '.mkv', '.mov', '.avi', '.m3u8', '.mpd', '.flv',
  '.wmv', '.ogv', '.ts'];
const VIDEO_HOSTS = ['vimeo.com', 'dailymotion.com', 'dai.ly', 'twitch.tv', 'streamable.com',
  'rutube.ru', 'ok.ru', 'vk.com', 'bilibili.com', 'tiktok.com', 'instagram.com',
  'facebook.com', 'fb.watch', 'twitter.com', 'x.com', 'reddit.com', 'pinterest.com',
  'tumblr.com', 'namasha.com', 'filimo.com', 'shenoto.com'];

export const REFUSED_MESSAGE = 'فقط لینک آپارات یا یوتیوب قبول می‌شه';
export const REMOVED_MARKER = '[لینک حذف شد]';
const URL_RE = /https?:\/\/[^\s<>"'«»]+|www\.[^\s<>"'«»]+/gi;
const TRAILING_RE = /[.,;:!?)\]}»«،؛؟…]+$/;

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase().replace(/\.$/, '');
  } catch {
    return '';
  }
}

function segments(path: string): string[] {
  return path.split('/').filter(Boolean);
}

export function resolveVideo(raw: string | null | undefined): ResolvedVideo | null {
  const text = String(raw ?? '').trim();
  if (!text) return null;
  let parsed: URL;
  try {
    parsed = new URL(text);
  } catch {
    return null;
  }
  if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) return null;
  const host = parsed.hostname.toLowerCase().replace(/\.$/, '');
  const parts = segments(parsed.pathname);
  let videoId = '';
  if (APARAT_HOSTS.includes(host)) {
    if (parts.length >= 2 && parts[0] === 'v') videoId = parts[1];
    else if (parts.length >= 5 && parts[0] === 'video' && parts[1] === 'video'
      && parts[2] === 'embed' && parts[3] === 'videohash') videoId = parts[4];
    if (!APARAT_HASH.test(videoId)) return null;
    return {
      url: text, provider: 'aparat', providerLabel: PROVIDER_LABELS.aparat, videoId,
      embed: `https://www.aparat.com/video/video/embed/videohash/${videoId}/vt/frame`
    };
  }
  if (YOUTUBE_HOSTS.includes(host) || SHORT_HOSTS.includes(host)) {
    if (SHORT_HOSTS.includes(host)) videoId = parts[0] ?? '';
    else if (parts[0] === 'watch') videoId = parsed.searchParams.get('v') ?? '';
    else if (parts.length >= 2 && ['shorts', 'embed', 'live', 'v', 'e'].includes(parts[0])) videoId = parts[1];
    if (!YOUTUBE_ID.test(videoId)) return null;
    return {
      url: text, provider: 'youtube', providerLabel: PROVIDER_LABELS.youtube, videoId,
      embed: `https://www.youtube-nocookie.com/embed/${videoId}`
    };
  }
  return null;
}

export function looksLikeVideo(url: string): boolean {
  const host = hostOf(url);
  if (!host) return false;
  if (APARAT_HOSTS.includes(host) || YOUTUBE_HOSTS.includes(host) || SHORT_HOSTS.includes(host)) return true;
  if (VIDEO_HOSTS.some((known) => host === known || host.endsWith(`.${known}`))) return true;
  try {
    const path = new URL(url).pathname.toLowerCase();
    return VIDEO_EXTENSIONS.some((ext) => path.endsWith(ext));
  } catch {
    return false;
  }
}

/** What the page may show for a comment: the same rule the server applies on read. */
export function sanitizeCommentText(body: string): { text: string; video: ResolvedVideo | null; removed: number } {
  const text = String(body ?? '');
  let video: ResolvedVideo | null = null;
  let removed = 0;
  const out: string[] = [];
  let cursor = 0;
  URL_RE.lastIndex = 0;
  for (let match = URL_RE.exec(text); match; match = URL_RE.exec(text)) {
    const raw = match[0];
    const trimmed = raw.replace(TRAILING_RE, '');
    const tail = raw.slice(trimmed.length);
    const candidate = trimmed.toLowerCase().startsWith('www.') ? `https://${trimmed}` : trimmed;
    out.push(text.slice(cursor, match.index));
    const found = resolveVideo(candidate);
    if (found) {
      out.push(raw);
      if (!video) video = found;
    } else if (looksLikeVideo(candidate)) {
      out.push(REMOVED_MARKER + tail);
      removed += 1;
    } else {
      out.push(raw);
    }
    cursor = match.index + raw.length;
  }
  out.push(text.slice(cursor));
  return { text: out.join(''), video, removed };
}

/** The fallback line under a player, in the provider's own name. */
export function openVideoLabel(provider: VideoProvider | string): string {
  return `باز کردن ویدیو در ${PROVIDER_LABELS[provider as VideoProvider] ?? 'منبع'}`;
}
