/**
 * Release 49 (speed) — the layout's site-wide data in one client store.
 *
 * `+layout.server.ts` already sends `siteContent` and `sources` in the layout data. The
 * layout syncs them into this store once per data change; components read the cached copy
 * instead of asking `/api/site-content` or `/api/sources` again on every navigation. Only
 * public, site-wide values live here — never a session or user record.
 */
import { defaultSiteContent, type SiteContent, type SourceSite } from '$lib/api';

class SiteLayoutStore {
  content = $state<SiteContent>(defaultSiteContent);
  sources = $state<SourceSite[]>([]);
  syncedAt = $state(0);

  apply(data: { siteContent?: SiteContent | null; sources?: SourceSite[] | null }) {
    if (data.siteContent) this.content = data.siteContent;
    if (Array.isArray(data.sources)) this.sources = data.sources;
    this.syncedAt = Date.now();
  }
}

export const siteStore = new SiteLayoutStore();
