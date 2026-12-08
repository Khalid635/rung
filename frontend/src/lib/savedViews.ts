import { z } from 'zod';

export const SavedViewSchema = z
  .object({
    id: z.string().min(1),
    label: z.string().min(1),
    filters: z.record(z.string(), z.unknown()),
    sort: z.string().min(1),
  })
  .strict();

export type SavedView = z.infer<typeof SavedViewSchema>;

export const SavedViewsSchema = z.array(SavedViewSchema);

export const SavedViewsStorageSchema = z.object({
  version: z.literal(1),
  views: SavedViewsSchema,
});

export type SavedViewsStorage = z.infer<typeof SavedViewsStorageSchema>;

export function parseSavedViews(raw: unknown): SavedView[] {
  if (raw == null) return [];
  const parsed = SavedViewsStorageSchema.safeParse(raw);
  if (parsed.success) return parsed.data.views;
  const legacy = SavedViewsSchema.safeParse(raw);
  return legacy.success ? legacy.data : [];
}

export function serializeSavedViews(views: SavedView[]): SavedViewsStorage {
  return { version: 1, views };
}

export const MAX_SAVED_VIEWS = 20;

export function upsertSavedView(
  views: SavedView[],
  next: SavedView,
): SavedView[] {
  const merged = [...views.filter((view) => view.id !== next.id), next];
  return merged.slice(-MAX_SAVED_VIEWS);
}
