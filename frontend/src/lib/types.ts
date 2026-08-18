/**
 * TypeScript mirror of the backend's Pydantic response models.
 *
 * These two files — backend/app/schemas/analysis.py and this one — describe
 * the same JSON. Keeping them in sync by hand is fine at this size and means
 * the frontend needs no code-generation step.
 */

export interface ScoreBreakdown {
  required_skills: number;
  preferred_skills: number;
  experience: number;
  role_alignment: number;
}

export type ScoreCategory = keyof ScoreBreakdown;

export interface AnalysisResult {
  score: number;
  match_level: string;
  score_breakdown: ScoreBreakdown;
  /** Weight each category actually carried. A category the job gave no data
   *  for is dropped, so this may contain fewer than four entries. */
  weights_used: Partial<Record<ScoreCategory, number>>;

  matching_skills: string[];
  missing_skills: string[];
  matched_preferred_skills: string[];
  missing_preferred_skills: string[];

  strengths: string[];
  experience_alignment: string;
  recommendations: string[];
  keywords: string[];
  summary: string;

  job_title: string | null;
  required_experience_years: number | null;
  candidate_experience_years: number | null;
  resume_roles: string[];

  disclaimer: string;
}
