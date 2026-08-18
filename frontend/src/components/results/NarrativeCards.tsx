import { Badge } from "../ui/Badge";
import { Card, CardTitle } from "../ui/Card";
import { CheckIcon, PlusIcon } from "../ui/icons";
import type { AnalysisResult } from "@/lib/types";

export function StrengthsCard({ result }: { result: AnalysisResult }) {
  if (result.strengths.length === 0) return null;

  return (
    <Card>
      <CardTitle>Your strengths</CardTitle>
      <ul className="space-y-3">
        {result.strengths.map((strength) => (
          <li key={strength} className="flex gap-3">
            <CheckIcon className="mt-1 h-4 w-4 text-primary-dark" />
            <span className="text-sm leading-relaxed text-ink">{strength}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function YearsFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface/60 px-4 py-3">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-1 text-base font-medium text-ink">{value}</p>
    </div>
  );
}

export function ExperienceCard({ result }: { result: AnalysisResult }) {
  if (!result.experience_alignment) return null;

  const required =
    result.required_experience_years !== null
      ? `${result.required_experience_years}+ years`
      : "Not stated";

  // Never assert a number the resume didn't support.
  const candidate =
    result.candidate_experience_years !== null
      ? `~${result.candidate_experience_years} years`
      : "Not clear from resume";

  return (
    <Card>
      <CardTitle>Experience alignment</CardTitle>

      <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <YearsFact label="Job asks for" value={required} />
        <YearsFact label="Your resume indicates" value={candidate} />
      </div>

      <p className="text-sm leading-relaxed text-ink">{result.experience_alignment}</p>
    </Card>
  );
}

export function RecommendationsCard({ result }: { result: AnalysisResult }) {
  if (result.recommendations.length === 0) return null;

  return (
    <Card>
      <CardTitle hint="Specific edits based on your resume and this job description.">
        Improve your resume for this role
      </CardTitle>

      <ol className="space-y-4">
        {result.recommendations.map((recommendation, index) => (
          <li key={recommendation} className="flex gap-3">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-semibold tabular-nums text-ink">
              {index + 1}
            </span>
            <span className="text-sm leading-relaxed text-ink">{recommendation}</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export function KeywordsCard({ result }: { result: AnalysisResult }) {
  if (result.keywords.length === 0) return null;

  return (
    <Card>
      <CardTitle hint="Terms from this job description worth including where they fit.">
        Relevant keywords
      </CardTitle>

      <div className="flex flex-wrap gap-2">
        {result.keywords.map((keyword) => (
          <Badge key={keyword} variant="keyword">
            <PlusIcon className="h-3.5 w-3.5 text-primary-dark" />
            {keyword}
          </Badge>
        ))}
      </div>

      <p className="mt-4 text-xs leading-relaxed text-muted">
        Only add skills and keywords that truthfully represent your experience.
      </p>
    </Card>
  );
}

export function SummaryCard({ result }: { result: AnalysisResult }) {
  if (!result.summary) return null;

  return (
    <section className="rounded-2xl border border-primary/40 bg-accent/30 p-6 sm:p-7">
      <h3 className="mb-3 text-lg font-semibold tracking-tight text-ink">AI summary</h3>
      <p className="text-sm leading-relaxed text-ink">{result.summary}</p>
    </section>
  );
}
