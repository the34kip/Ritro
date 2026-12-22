/**
 * Patch notes of one listing («اخبار و تغییرات»), as the publishing and admin forms use them.
 *
 * The form keeps a plain list of drafts; this module reads the saved entries and, on save,
 * sends only what actually changed: new rows are created, edited rows are patched by id and
 * a row the editor removed is deleted. Nothing here invents an entry or a date.
 */
import { api } from '$lib/api';

export type PatchDraft = {
  /** Absent on a row the editor has not saved yet. */
  id?: number;
  version: string;
  title: string;
  body: string;
  /** A plain `YYYY-MM-DD` for the date input; empty when the entry has no date of its own. */
  released_at: string;
};

const toDateInput = (value: string | null | undefined): string => {
  const text = String(value ?? '').trim();
  return text ? text.slice(0, 10) : '';
};

/** The saved entries of one listing, newest first, in the shape the form edits. */
export async function loadPatches(listingId: number): Promise<PatchDraft[]> {
  try {
    const payload = await api<{ items: { id: number; version: string; title: string; body: string; released_at: string | null }[] }>(
      `/api/admin/downloads/${listingId}/patches`
    );
    return (payload.items ?? []).map((entry) => ({
      id: entry.id,
      version: entry.version ?? '',
      title: entry.title ?? '',
      body: entry.body ?? '',
      released_at: toDateInput(entry.released_at)
    }));
  } catch {
    // A listing nobody has written notes for, or an account that may not read them: the form
    // simply starts with an empty repeater rather than blocking the rest of the edit.
    return [];
  }
}

const shape = (draft: PatchDraft) => ({
  version: draft.version.trim(),
  title: draft.title.trim(),
  body: draft.body,
  released_at: draft.released_at ? draft.released_at : null
});

/**
 * Apply the repeater's final state to the server: create the new rows, patch the edited ones,
 * delete the ones taken out. Returns how many writes were made, for the page's notice.
 */
export async function syncPatches(listingId: number, before: PatchDraft[], after: PatchDraft[]): Promise<number> {
  const keptIds = new Set(after.map((row) => row.id).filter((id): id is number => typeof id === 'number'));
  const original = new Map(before.filter((row) => row.id).map((row) => [row.id as number, row]));
  let writes = 0;

  for (const id of original.keys()) {
    if (!keptIds.has(id)) {
      await api(`/api/admin/downloads/patches/${id}`, { method: 'DELETE' });
      writes += 1;
    }
  }

  for (const row of after) {
    if (!row.title.trim()) continue;
    if (!row.id) {
      await api(`/api/admin/downloads/${listingId}/patches`, { method: 'POST', body: JSON.stringify(shape(row)) });
      writes += 1;
      continue;
    }
    const old = original.get(row.id);
    const next = shape(row);
    const changed = !old
      || old.version !== row.version || old.title !== row.title
      || old.body !== row.body || toDateInput(old.released_at) !== toDateInput(row.released_at);
    if (changed) {
      await api(`/api/admin/downloads/patches/${row.id}`, { method: 'PATCH', body: JSON.stringify(next) });
      writes += 1;
    }
  }
  return writes;
}
