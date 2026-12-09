/* Saved views — named filter sets for the Practice page, stored in
   localStorage (server-backed later). A view remembers tag + rating band +
   hideSolved, so one click re-applies a favourite filter combination. */
import { useCallback, useState } from 'react';
import {
  parseSavedViewsJson,
  SAVED_VIEWS_KEY,
  type SavedView,
  type SavedViewDraft,
} from '../lib/savedViews';

// The SavedView shape lives in ../lib/savedViews so its parsing can be
// unit-tested without React; re-export it so existing imports keep working.
export type { SavedView, SavedViewDraft } from '../lib/savedViews';

function load(): SavedView[] {
  try {
    return parseSavedViewsJson(localStorage.getItem(SAVED_VIEWS_KEY));
  } catch {
    return [];
  }
}

export function useSavedViews() {
  const [views, setViews] = useState<SavedView[]>(load);

  const save = useCallback((draft: SavedViewDraft) => {
    const next: SavedView[] = [...load(), { ...draft, id: `${Date.now()}` }];
    localStorage.setItem(SAVED_VIEWS_KEY, JSON.stringify(next));
    setViews(next);
  }, []);

  const remove = useCallback((id: string) => {
    const next = load().filter((v) => v.id !== id);
    localStorage.setItem(SAVED_VIEWS_KEY, JSON.stringify(next));
    setViews(next);
  }, []);

  return { views, save, remove };
}
