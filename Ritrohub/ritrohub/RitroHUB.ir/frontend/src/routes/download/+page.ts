import type { PageLoad } from './$types';

type LauncherInfo = { version?: string; tag?: string; file?: string; size_bytes?: number; sha256?: string; requirements?: string[]; changelog?: string[]; released_at?: string } | null;
type MobileInfo = { available?: boolean; version?: string; apk?: string; pwa_path?: string; note?: string } | null;
type Release = { tag?: string; name?: string; published_at?: string; url?: string; notes?: string };

async function jsonOrNull(url: string, fetcher: typeof fetch): Promise<any> {
  try {
    const res = await fetcher(url);
    if (!res.ok) return null;
    return await res.json();
  } catch { return null; }
}

export const load: PageLoad = async ({ fetch }) => {
  const [launcher, launcherQt, mobile] = await Promise.all([
    jsonOrNull('/launcher/launcher.json', fetch),
    jsonOrNull('/launcher/launcher-qt.json', fetch),
    jsonOrNull('/launcher/mobile.json', fetch)
  ]);
  let releases: Release[] = [];
  try {
    const res = await fetch('https://api.github.com/repos/the34kip/Ritro/releases?per_page=6', {
      headers: { accept: 'application/vnd.github+json' }
    });
    if (res.ok) {
      const rows = await res.json();
      if (Array.isArray(rows)) {
        releases = rows.slice(0, 6).map((r: any) => ({
          tag: String(r.tag_name || ''),
          name: String(r.name || r.tag_name || ''),
          published_at: String(r.published_at || ''),
          url: String(r.html_url || ''),
          notes: String(r.body || '').slice(0, 240)
        }));
      }
    }
  } catch { releases = []; }
  return {
    launcher: (launcher ?? null) as LauncherInfo,
    launcherQt: (launcherQt ?? null) as LauncherInfo,
    mobile: (mobile ?? null) as MobileInfo,
    releases
  };
};
