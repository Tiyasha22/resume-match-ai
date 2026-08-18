import type { AnalysisResult } from "@/lib/types";

/**
 * The headline number, drawn as an SVG ring.
 *
 * A circle's circumference is 2 * pi * r. Setting strokeDasharray to that
 * circumference and strokeDashoffset to the unfilled remainder is the standard
 * way to draw a partial ring without any charting library.
 */
function ScoreRing({ score }: { score: number }) {
  const radius = 62;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - Math.min(100, Math.max(0, score)) / 100);

  return (
    <div className="relative h-40 w-40 shrink-0">
      <svg viewBox="0 0 150 150" className="h-full w-full -rotate-90">
        <circle cx="75" cy="75" r={radius} fill="none" stroke="#ddeb9d" strokeWidth="12" />
        <circle
          cx="75"
          cy="75"
          r={radius}
          fill="none"
          stroke="#a0c878"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-4xl font-semibold tabular-nums tracking-tight text-ink">
          {score}%
        </span>
      </div>
    </div>
  );
}

export function ScoreCard({ result }: { result: AnalysisResult }) {
  return (
    <section className="rounded-2xl border border-line bg-white p-6 shadow-[0_1px_2px_rgba(44,53,36,0.04)] sm:p-8">
      <div className="flex flex-col items-center gap-6 sm:flex-row sm:gap-8">
        <ScoreRing score={result.score} />

        <div className="min-w-0 text-center sm:text-left">
          <p className="text-sm font-medium uppercase tracking-wide text-muted">Your match</p>
          <p className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            {result.match_level}
          </p>
          {result.job_title ? (
            <p className="mt-2 text-base text-muted">
              against <span className="text-ink">{result.job_title}</span>
            </p>
          ) : null}
          <p className="mt-4 max-w-md text-sm leading-relaxed text-muted">
            This is an AI-assisted compatibility estimate calculated from the skills and
            experience found in your resume. It is not an ATS score.
          </p>
        </div>
      </div>
    </section>
  );
}
