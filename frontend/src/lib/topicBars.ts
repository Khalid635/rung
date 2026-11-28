/* Topic bars for the topic-strength chart (Analytics + Dashboard).
   Batch 11: TopicRadar used to sort by attempted and slice the top 8,
   silently dropping tags -- for a user with 11 tags, dsu/trees/data
   structures never rendered. Every tag is shown now, most-attempted
   first; ties keep the backend's order (Array.sort is stable). */
import type { TagStrength } from '../api/types';

export function selectTopicBars(tags: TagStrength[]): TagStrength[] {
  return [...tags].sort((a, b) => b.attempted - a.attempted);
}
