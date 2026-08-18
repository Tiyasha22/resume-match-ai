import { Card, CardTitle } from "../ui/Card";
import type { AnalysisResult, ScoreCategory } from "@/lib/types";

const LABELS: Record<ScoreCategory, string> = {
  required_skills: "Required skills",
  preferred_skills: "Preferred skills",
  experience: "Experience",
  role_alignment: "Role alignment",
};

const ORDER: ScoreCategory[] = [
  "required_skills",
  "preferred_skills",
  "experience",
  "role_alignment",
];

/**
 * Showing the components of the score is what makes it defensible. The weight
 * beside each row is the weight that was *actually* applied — categories the
 * job description gave no information about are dropped and their weight is
 * redistributed, so these can differ from the 50/15/20/15 defaults.
 */
export function ScoreBreakdownCard({ result }: { result: AnalysisResult }) {
  return (
    <Card>
      <CardTitle hint="How each part contributed to the score above.">Score breakdown</CardTitle>

      <ul className="space-y-5">
        {ORDER.map((key) => {
          const weight = result.weights_used[key];
          const counted = typeof weight === "number" && weight > 0;
          const value = result.score_breakdown[key];

          return (
            <li key={key}>
              <div className="flex items-baseline justify-between gap-4">
                <span className="text-sm font-medium text-ink">{LABELS[key]}</span>
                <span className="text-sm tabular-nums text-muted">
                  {counted ? `${value}%` : "Not scored"}
                </span>
              </div>

              <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface">
                <div
                  className={`h-full rounded-full ${counted ? "bg-primary" : "bg-line"}`}
                  style={{ width: `${counted ? value : 0}%` }}
                />
              </div>

              <p className="mt-1.5 text-xs text-muted">
                {counted
                  ? `${Math.round(weight * 100)}% of the final score`
                  : "The job description didn't provide anything to measure here, so this category was left out and its weight redistributed."}
              </p>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
