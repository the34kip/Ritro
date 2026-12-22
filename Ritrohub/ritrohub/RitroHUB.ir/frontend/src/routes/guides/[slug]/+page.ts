import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';
import { findGuide, type Guide } from '$lib/guides';
import { findNote, notes } from '$lib/weblog';

/**
 * One guide. The words live in $lib/guides.ts; the product notes that used to live under
 * /weblog are merged in here as «یادداشت» pages (release 104), and the old /weblog/<slug>
 * addresses redirect here.
 */
export const load: PageLoad = async ({ params }) => {
  const guide = findGuide(params.slug);
  if (guide) return { guide };
  const note = findNote(params.slug);
  if (note) {
    const asGuide: Guide = {
      slug: note.slug,
      title: note.titleFa,
      summary: note.textFa,
      intro: note.textFa,
      topic: 'یادداشت',
      blocks: [
        { type: 'p', text: note.textFa },
        { type: 'note', text: note.textEn ? note.linkFa : note.linkFa, href: note.href, linkLabel: note.linkFa }
      ],
      related: notes.filter((row) => row.slug !== note.slug).map((row) => row.slug)
    };
    return { guide: asGuide };
  }
  throw error(404, 'این راهنما پیدا نشد');
};
