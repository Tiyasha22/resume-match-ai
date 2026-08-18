import { ScoreBreakdownCard } from "./ScoreBreakdownCard";
import { ScoreCard } from "./ScoreCard";
import { MatchingSkillsCard, MissingSkillsCard } from "./SkillsCards";
import {
  ExperienceCard,
  KeywordsCard,
  RecommendationsCard,
  StrengthsCard,
  SummaryCard,
} from "./NarrativeCards";
import type { AnalysisResult } from "@/lib/types";

/** Assembles the full report. Ordered so the headline number comes first and
 *  the reasoning behind it follows immediately. */
export function ResultsPanel({ result }: { result: AnalysisResult }) {
  return (
    <div className="space-y-6">
      <ScoreCard result={result} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ScoreBreakdownCard result={result} />
        <div className="space-y-6">
          <MatchingSkillsCard result={result} />
          <MissingSkillsCard result={result} />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <StrengthsCard result={result} />
        <ExperienceCard result={result} />
      </div>

      <RecommendationsCard result={result} />
      <KeywordsCard result={result} />
      <SummaryCard result={result} />

      <p className="px-1 pb-2 text-xs leading-relaxed text-muted">{result.disclaimer}</p>
    </div>
  );
}
