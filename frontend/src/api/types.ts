/* Shared types — shapes match the FastAPI responses in backend/app/main.py. */
import type { Dict, WhyInfo } from '../i18n/dict';
import type { ScoreFactors } from '../lib/score';

export type { WhyInfo };

export interface ProblemRef {
  contest_id: number;
  index: string;
  name: string;
  rating: number | null;
  tags: string[];
  /** Codeforces for now — other OJs later (Phase 3 scaffolding). */
  platform?: string;
}

export interface Recommendation extends ProblemRef {
  why: WhyInfo;
  /** Rule-based score 0–100 (blueprint §6). Absent on old demo payloads. */
  score?: number;
  /** The four score factors (W/D/R/P, 0–100 each) — same formula as the
      landing "Why this problem?" breakdown (lib/score). Absent when the
      backend predates the premium-apply batch. */
  factors?: ScoreFactors;
}

/* ---------- Phase 3 — ML solvability prediction ---------- */

/** Held-out metrics for the rule-based baseline (as a probability). */
export interface MlBaselineEval {
  accuracy: number;
  brier: number;
  auc: number | null;
}

/** Held-out metrics for one ML candidate (CV + test split). */
export interface MlModelEval {
  cv_auc: number | null;
  cv_brier: number;
  test_accuracy: number;
  test_brier: number;
  test_auc: number | null;
}

export interface MlStatus {
  trained: boolean;
  reason?: string;
  model_type?: string;
  trained_at?: string;
  n_rows?: number;
  n_solved?: number;
  demo_rows?: number;
  real_rows?: number;
  sources?: Record<string, number>;
  features?: string[];
  shipped?: boolean;
  ship_reason?: string;
  bias_note?: string;
  evaluation?: {
    baseline: MlBaselineEval;
    random_forest: MlModelEval;
    logreg: MlModelEval;
    hist_gb: MlModelEval;
    calibration: {
      tried: string;
      cv_brier_uncalibrated: number;
      cv_brier_calibrated: number;
      shipped_calibrated: boolean;
    };
  };
}

export interface MlPredictionsResponse {
  recommendations: (Recommendation & { solvability?: number | null })[];
  model: MlStatus;
}

/** Honest trained-on label: demo data, real data, or both. */
export function trainedOnLabel(m: MlStatus, t: Dict): string {
  const real = m.real_rows ?? 0;
  const demo = m.demo_rows ?? 0;
  if (real > 0 && demo > 0) return t.predTrainedLabelMixed;
  if (real > 0) return t.predTrainedLabelReal;
  return t.predTrainedLabelDemo;
}

export interface SubmissionRow {
  problem: ProblemRef;
  verdict: string;
  language: string | null;
  submitted_at: string;
}

export interface TagStrength {
  tag: string;
  attempted: number;
  solved: number;
  acceptance: number;
  avg_wrong_attempts: number;
  last_solve: string | null;
  weak: boolean;
  /** Weighted weakness 0–1 (blueprint §5). Absent on old demo payloads. */
  weak_score?: number;
  factors?: {
    acceptance: number;
    wrong_ratio: number;
    recent_acceptance: number;
    avg_attempted_rating: number | null;
  };
}

export interface RatingPoint {
  contest: string;
  rating: number;
  date: string;
}

export interface HeatDay {
  date: string;
  count: number;
}

export interface CumulativePoint {
  date: string;
  solved: number;
}

export interface RevisionItem {
  id: number;
  problem: ProblemRef;
  interval_days: number;
  due_date: string;
  last_result: string | null;
  wrong_attempts: number;
  done: boolean;
}

export interface DashboardData {
  user: { handle: string | null; rating: number | null; rank?: string };
  stats: { rating: number | null; solved: number; streak: number; revisions_due: number } | null;
  rating_history: RatingPoint[];
  today_plan: { problems: Recommendation[]; revisions: RevisionItem[] };
  tag_strengths: TagStrength[];
  heatmap: HeatDay[];
  recent: SubmissionRow[];
  cumulative: CumulativePoint[];
  total_submissions: number;
  has_handle: boolean;
  synced: boolean;
  demo?: boolean;
}

export interface SyncStatus {
  status: 'never' | 'pending' | 'running' | 'done' | 'failed';
  total_synced: number;
  last_synced_at: string | null;
  error: string | null;
}

/* ---------- Phase 2 ---------- */

export interface DifficultyBucket {
  bucket: string;
  attempted: number;
  solved: number;
  acceptance: number;
}

export interface Milestone {
  threshold: number;
  unlocked: boolean;
  solved: number;
}

export interface ContestAnalysis {
  contest_id: number;
  contest_name: string;
  date: string;
  old_rating: number | null;
  new_rating: number;
  delta: number | null;
  solved_that_day: number;
  attempted_that_day: number;
  weak_tags_that_day: string[];
}

export interface AnalyticsData {
  peak_rating: number | null;
  current_rating: number | null;
  streak: number;
  longest_streak: number;
  solved: number;
  buckets: DifficultyBucket[];
  tag_strengths: TagStrength[];
  milestones: Milestone[];
  contests: ContestAnalysis[];
}

export interface CalendarDay {
  date: string;
  solved: number;
  attempted: number;
}

export interface CalendarMonth {
  year: number;
  month: number;
  days: CalendarDay[];
}

export interface WeekStats {
  week_start: string;
  solved: number;
  attempted: number;
  acceptance: number;
  tag_acceptance: Record<string, { solved: number; attempted: number; acceptance: number }>;
}

export interface WeakMovement {
  tag: string;
  this_week: number | null;
  last_week: number | null;
  delta: number | null;
  weak_score: number;
}

export interface WeeklyReportData {
  current: WeekStats;
  previous: WeekStats;
  weak_movement: WeakMovement[];
  focus: string[];
  top_tags: { tag: string; solved: number; attempted: number; acceptance: number }[];
  archive: WeekStats[];
}

export interface ProblemNote {
  body: string;
  updated_at: string | null;
}

export interface ProblemDetailData {
  problem: ProblemRef;
  attempts: number;
  wrong_attempts: number;
  solved: boolean;
  first_attempt: string | null;
  last_attempt: string | null;
  submissions: {
    verdict: string;
    language: string | null;
    submitted_at: string;
    time_consumed: number | null;
    memory_consumed: number | null;
    /** Batch 2: tests passed before the verdict (null if unknown). */
    passed_test_count: number | null;
  }[];
  revision: {
    id: number;
    interval_days: number;
    due_date: string;
    last_result: string | null;
  } | null;
  note: ProblemNote;
  preference: string | null;
}

/* ---------- AI Hint Ladder ---------- */
export interface HintStep {
  step: number;
  text: string;
  lang: string;
  created_at: string;
}

export interface HintsResponse {
  configured: boolean;
  hints: HintStep[];
  used_today: number;
  limit: number;
}

export interface HintUnlockResponse {
  step: number;
  text: string;
  cached: boolean;
  used_today: number;
  limit: number;
}

/* ---------- Batch 2 — failure-pattern analysis ---------- */

export interface FailureTopicPattern {
  tag: string;
  wrong: number;
  verdicts: Record<string, number>;
  median_passed: number | null;
  early_share: number | null;
  late_share: number | null;
  /** early/late: one stage dominates (>= 60% of known test counts).
      mixed: spread across stages. thin: too little data to claim a
      pattern — the counts are shown, the pattern is not. */
  signal: 'early' | 'late' | 'mixed' | 'thin';
}

export interface FailureProblemPattern {
  problem: ProblemRef;
  wrong_attempts: number;
  solved: boolean;
  verdicts: string[];
  passed_tests: number[];
  median_passed: number | null;
  first_attempt: string;
  last_attempt: string;
}

export interface FailurePatternsData {
  total_submissions: number;
  total_wrong: number;
  with_test_data: number;
  without_test_data: number;
  enough_data: boolean;
  verdict_breakdown: { verdict: string; count: number }[];
  test_stages: { early: number; middle: number; late: number; unknown: number };
  per_topic: FailureTopicPattern[];
  per_problem: FailureProblemPattern[];
  wrong_before_first_ac: {
    zero: number;
    one_two: number;
    three_plus: number;
    median: number | null;
    solved_problems: number;
  };
  recent: {
    window_days: number;
    total_wrong: number;
    verdict_breakdown: { verdict: string; count: number }[];
    top_topics: { tag: string; wrong: number }[];
  };
}

/* ---------- Batch 4 — contest post-mortem ---------- */

export interface PostmortemProblemRow {
  problem: ProblemRef;
  attempts: number;
  wrong_attempts: number;
  solved: boolean;
  first_attempt: string;
  last_attempt: string;
  minutes_to_solve: number | null;
  verdicts: string[];
}

export interface PostmortemWeakTopic {
  tag: string;
  attempted: number;
  solved: number;
  acceptance: number;
}

export interface PostmortemData {
  contest_id: number;
  contest_name: string | null;
  has_data: boolean;
  attempted: number;
  solved: number;
  total_submissions: number;
  verdict_breakdown: { verdict: string; count: number }[];
  first_submission: string | null;
  last_submission: string | null;
  time_spent_minutes: number | null;
  per_problem: PostmortemProblemRow[];
  unsolved: ProblemRef[];
  weak_topics: PostmortemWeakTopic[];
  practice_next_week: { topics: string[]; problems: ProblemRef[] };
}

export interface PostmortemListItem {
  contest_id: number;
  contest_name: string | null;
  attempted: number;
  solved: number;
  submissions: number;
  first_activity: string;
  last_activity: string;
}

export interface PostmortemAnalysisResponse {
  analysis: string | null;
  lang: string | null;
  model: string | null;
  created_at: string | null;
  configured: boolean;
  used_today: number;
  limit: number;
}

export interface PostmortemAnalysisGenerate {
  contest_id: number;
  text: string;
  cached: boolean;
  used_today: number;
  limit: number;
}

export interface SettingsData {
  email: string | null;
  email_verified: boolean;
  totp_enabled: boolean;
  has_password: boolean;
  cf_handle: string | null;
  rank: string | null;
  current_rating: number | null;
  weekly_goal: number;
  public_profile: boolean;
  solved_this_week: number;
  week_start: string;
}

/* ---------- Batch 5 — public profile / friend compare ---------- */

export interface PublicProfileTag {
  tag: string;
  solved: number;
  attempted: number;
  acceptance: number;
}

export interface PublicProfile {
  handle: string;
  rank: string | null;
  current_rating: number | null;
  solved: number;
  attempted: number;
  current_streak: number;
  top_tags: PublicProfileTag[];
  last_synced_at: string | null;
}

/** Codeforces rank from rating — colours come from the --rank-* tokens. */
export function rankOf(rating: number | null): { name: string; token: string } {
  if (rating === null || rating === undefined) return { name: 'Unrated', token: 'var(--rank-newbie)' };
  if (rating < 1200) return { name: 'Newbie', token: 'var(--rank-newbie)' };
  if (rating < 1400) return { name: 'Pupil', token: 'var(--rank-pupil)' };
  if (rating < 1600) return { name: 'Specialist', token: 'var(--rank-specialist)' };
  if (rating < 1900) return { name: 'Expert', token: 'var(--rank-expert)' };
  if (rating < 2100) return { name: 'Candidate Master', token: 'var(--rank-cm)' };
  if (rating < 2300) return { name: 'Master', token: 'var(--rank-master)' };
  if (rating < 2400) return { name: 'International Master', token: 'var(--rank-master)' };
  if (rating < 2600) return { name: 'Grandmaster', token: 'var(--rank-gm)' };
  if (rating < 3000) return { name: 'International Grandmaster', token: 'var(--rank-gm)' };
  return { name: 'Legendary Grandmaster', token: 'var(--rank-gm)' };
}

export function cfUrl(p: ProblemRef): string {
  return `https://codeforces.com/problemset/problem/${p.contest_id}/${p.index}`;
}
