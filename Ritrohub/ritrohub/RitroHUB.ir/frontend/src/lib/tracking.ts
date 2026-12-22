/**
 * Download clicks (release 77).
 *
 * Hosted files (the ones this site stores under /data/downloads) are never linked
 * directly: the page asks POST /api/downloads/<slug>/request, which checks the session,
 * counts the download and answers either a short-lived token URL (/api/download/<token>)
 * or { ready: false } when the file is not uploaded yet / the download server is not
 * configured. External source-site links still open directly and are counted on the side
 * with a beacon, exactly as before.
 */
export type DownloadRequestResult = {
  ready: boolean;
  url?: string;
  filename?: string;
  code?: string;
  message?: string;
  expires_in?: number;
  external?: boolean;
};

export class DownloadRequestError extends Error {
  status: number;
  code: string;
  constructor(message: string, status = 0, code = '') {
    super(message);
    this.name = 'DownloadRequestError';
    this.status = status;
    this.code = code;
  }
}

/** Ask the backend for a signed download link (hosted files only). */
export async function requestDownload(
  slug: string,
  part = 1,
  editionId: number | null = null
): Promise<DownloadRequestResult> {
  const response = await fetch(`/api/downloads/${encodeURIComponent(slug)}/request`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ part: Math.max(1, Number(part) || 1), edition_id: editionId ?? null })
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = (payload as any)?.detail;
    const message = typeof detail === 'string' && detail.trim()
      ? detail.trim()
      : 'دانلود شروع نشد؛ یه بار دیگه بزن';
    const code = typeof (payload as any)?.code === 'string' ? (payload as any).code : '';
    throw new DownloadRequestError(message, response.status, code);
  }
  return payload as DownloadRequestResult;
}

/** Count one press of an external download link (beacon, failures ignored). */
export function countDownload(slug: string, part = 1): void {
  if (typeof window === 'undefined' || !slug) return;
  const url = `/api/downloads/${encodeURIComponent(slug)}/click?part=${Math.max(1, Number(part) || 1)}`;
  try {
    if (navigator.sendBeacon) {
      const body = new Blob([JSON.stringify({ part })], { type: 'application/json' });
      if (navigator.sendBeacon(url, body)) return;
    }
  } catch {
    /* fall through to the fetch below */
  }
  try {
    void fetch(url, { method: 'POST', keepalive: true, credentials: 'include' }).catch(() => {});
  } catch {
    /* the link already opened; a count that cannot be sent is not an error to show */
  }
}

/** The first download part's stored address, when the payload carries an external one. */
export function firstPartUrl(item: { first_part_url?: string; download_parts?: { url?: string }[] }): string {
  const direct = (item.first_part_url ?? '').trim();
  if (direct) return direct;
  const parts = item.download_parts ?? [];
  return (parts[0]?.url ?? '').trim();
}

/** True when the first part is a hosted file that must go through the request endpoint. */
export function firstPartHosted(item: { first_part_hosted?: boolean }): boolean {
  return Boolean(item?.first_part_hosted);
}
