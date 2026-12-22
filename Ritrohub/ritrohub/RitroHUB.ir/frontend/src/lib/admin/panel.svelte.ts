/**
 * The panel's own read of the server: one overview request, shared.
 *
 * Every admin page asks the same endpoint for its counts and its capabilities, and the
 * shell draws its sidebar from the same answer. Keeping it in one small store means the
 * sidebar and the page never disagree about a number, and opening a page is one request,
 * not two. Nothing is invented here: every count is a column count from /api/admin/overview.
 *
 * Data is loaded from onMount (the panel is private and never server-rendered), so this
 * module state only ever lives in the browser.
 */
import { api } from '$lib/api';

/** What this account may use; each true one is also enforced by the server. */
export type Capabilities = {
  content: boolean;
  queue: boolean;
  delete_downloads: boolean;
  tags: boolean;
  sources: boolean;
  reports: boolean;
  feedback: boolean;
  users: boolean;
  audit: boolean;
  allowlist: boolean;
  site_content: boolean;
  ads: boolean;
  private_mode: boolean;
  community: boolean;
  analytics?: boolean;
};

/** The owner identity the server proves from the configured GitHub account. */
/** Newest GameBanana pipeline run (release 54): time and count for the dashboard line. */
export type GamebananaLast = {
  ran_at: string | null;
  total: number;
  created: number;
  updated: number;
  failed: number;
  published?: number;
  source: string;
};

export type OwnerIdentity = {
  provider: string;
  github_username: string;
  github_id: number | null;
  account_id: number | null;
  account_username: string | null;
  authenticated: boolean;
};

export type Overview = {
  users: number;
  downloads_pending: number;
  downloads_approved: number;
  comments: number;
  community_topics?: number;
  community_posts?: number;
  sources: number;
  sources_active: number;
  tickets_open: number;
  reports_open: number;
  feedback_open: number;
  /** User content submissions (/submit): waiting, paid ones awaiting payment, all. */
  submissions_pending?: number;
  submissions_total?: number;
  /** Release 108: GitHub project submissions waiting in /admin/github-projects. */
  github_projects_pending?: number;
  tags_total: number;
  tags_pending: number;
  /** Today's public page visits (Tehran day), release 50. */
  visits_today?: number;
  /** Newest GameBanana import run (time + count), release 54. */
  gamebanana_last?: GamebananaLast | null;
  /** Quiet comments the sweep would remove in the next 48 hours (R1-lite21). */
  comments_expiring: {
    id: number; listing_slug: string; listing_title: string; listing_url?: string; author: string;
    excerpt: string; star_count: number; expires_at: string;
  }[];
  capabilities: Capabilities;
  role_label: string;
  is_pro?: boolean;
  pro_expires_at?: string | null;
  owner: OwnerIdentity | null;
};

export const panel = $state({
  data: null as Overview | null,
  loading: false,
  error: '',
  started: false
});

/** Read the overview once; `force` re-reads it after a page changed something. */
export async function loadPanel(force = false): Promise<void> {
  if (panel.loading) return;
  if (panel.started && !force && panel.data) return;
  panel.loading = true;
  panel.error = '';
  try {
    panel.data = await api<Overview>('/api/admin/overview');
    panel.started = true;
  } catch (cause) {
    panel.error = cause instanceof Error ? cause.message : 'پنل باز نشد؛ دوباره وارد شو';
  } finally {
    panel.loading = false;
  }
}
