/* Saved views — named filter sets for the Practice page, stored in
   localStorage. The shape is the one the app already saves and reads,
   so parsing must accept it: id, name, tag, minRating, maxRating and
   hideSolved. Entries are validated one by one, so a single malformed
   entry cannot wipe the rest of a user's saved views. */

export const SAVED_VIEWS_KEY = 'cp_saved_views_v1';

export type SavedView = {
  id: string;
  name: string;
  tag: string;
  minRating: string;
  maxRating: string;
  hideSolved: boolean;
};

export type SavedViewDraft = Omit<SavedView, 'id'>;

export function isSavedView(value: unknown): value is SavedView {
  if (typeof value !== 'object' || value === null) return false;
  const view = value as Record<string, unknown>;
  return (
    typeof view.id === 'string' &&
    view.id.length > 0 &&
    typeof view.name === 'string' &&
    typeof view.tag === 'string' &&
    typeof view.minRating === 'string' &&
    typeof view.maxRating === 'string' &&
    typeof view.hideSolved === 'boolean'
  );
}

export function parseSavedViews(raw: unknown): SavedView[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(isSavedView);
}

export function parseSavedViewsJson(raw: string | null): SavedView[] {
  if (raw == null) return [];
  try {
    return parseSavedViews(JSON.parse(raw));
  } catch {
    return [];
  }
}
