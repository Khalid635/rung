/* Saved views — parsing for the Practice page's saved filter views.
   Pure functions with no React dependency, so they can be unit-tested
   with node --test. A view remembers tag + rating band + hideSolved, so
   one click re-applies a favourite filter combination. */

export interface SavedView {
  id: string;
  name: string;
  tag: string;
  minRating: string;
  maxRating: string;
  hideSolved: boolean;
}

export type SavedViewDraft = Omit<SavedView, 'id'>;

/** The localStorage key the hook reads and writes. */
export const SAVED_VIEWS_KEY = 'cp_saved_views_v1';

/** Whether an unknown value is a complete SavedView: every field must be
 * present with the right type. Anything else is dropped, never rendered. */
export function isSavedView(value: unknown): value is SavedView {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.id === 'string' &&
    typeof v.name === 'string' &&
    typeof v.tag === 'string' &&
    typeof v.minRating === 'string' &&
    typeof v.maxRating === 'string' &&
    typeof v.hideSolved === 'boolean'
  );
}

/** The valid views in an unknown value: [] for anything that is not an array. */
export function parseSavedViews(value: unknown): SavedView[] {
  if (!Array.isArray(value)) return [];
  return value.filter(isSavedView);
}

/** Parse the raw localStorage string: [] for empty, corrupted or
 * non-array JSON, and for stored arrays the valid views in it. */
export function parseSavedViewsJson(raw: string | null): SavedView[] {
  if (!raw) return [];
  try {
    return parseSavedViews(JSON.parse(raw));
  } catch {
    return [];
  }
}
