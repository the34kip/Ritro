import type { RequestHandler } from './$types';

/** /rss.xml — RSS 2.0 of the latest 50 approved listings, served by the API. */
const EMPTY_FEED =
  '<?xml version="1.0" encoding="utf-8"?>\n' +
  '<rss version="2.0"><channel><title>تازه‌های ریتروهاب — بازی، مود و فارسی‌ساز</title>' +
  '<link>https://ritrohub.ir/downloads</link>' +
  '<description>آخرین بازی‌ها، مودها، فارسی‌سازها و ابزارهای تأییدشدهٔ ریتروهاب.</description>' +
  '</channel></rss>\n';

export const GET: RequestHandler = async ({ fetch }) => {
  try {
    const response = await fetch('/api/rss.xml?limit=50');
    if (response.ok) {
      const xml = await response.text();
      if (xml.includes('<rss')) {
        return new Response(xml, {
          headers: { 'Content-Type': 'application/rss+xml; charset=utf-8', 'Cache-Control': 'public, max-age=900' }
        });
      }
    }
  } catch { /* an empty valid feed beats a 500 for a crawler */ }
  return new Response(EMPTY_FEED, {
    headers: { 'Content-Type': 'application/rss+xml; charset=utf-8', 'Cache-Control': 'public, max-age=120' }
  });
};
