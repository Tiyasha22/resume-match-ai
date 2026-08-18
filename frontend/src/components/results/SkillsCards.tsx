import { Badge } from "../ui/Badge";
import { Card, CardTitle } from "../ui/Card";
import { CheckIcon } from "../ui/icons";
import type { AnalysisResult } from "@/lib/types";

export function MatchingSkillsCard({ result }: { result: AnalysisResult }) {
  const matched = [...result.matching_skills, ...result.matched_preferred_skills];

  return (
    <Card>
      <CardTitle hint="Skills the job asks for that were found in your resume.">
        Matching skills
      </CardTitle>

      {matched.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {matched.map((skill) => (
            <Badge key={skill} variant="match">
              <CheckIcon className="h-3.5 w-3.5 text-primary-dark" />
              {skill}
            </Badge>
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted">
          None of the skills listed in this job description were found in your resume. If you do
          have this experience, the suggestions below will help you surface it.
        </p>
      )}
    </Card>
  );
}

export function MissingSkillsCard({ result }: { result: AnalysisResult }) {
  const { missing_skills: required, missing_preferred_skills: preferred } = result;

  if (required.length === 0 && preferred.length === 0) {
    return (
      <Card>
        <CardTitle>Skills to address</CardTitle>
        <p className="text-sm text-muted">
          Every skill this job listed was found somewhere in your resume.
        </p>
      </Card>
    );
  }

  return (
    <Card>
      {/* Wording matters here. A skill that is absent from a document is not
          evidence that the candidate lacks it, and the copy must not imply
          otherwise. */}
      <CardTitle hint="Not found in your resume — you may still have this experience.">
        Skills to address
      </CardTitle>

      {required.length > 0 ? (
        <div className="mb-5">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Required</p>
          <div className="flex flex-wrap gap-2">
            {required.map((skill) => (
              <Badge key={skill} variant="gap">
                {skill}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}

      {preferred.length > 0 ? (
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">
            Nice to have
          </p>
          <div className="flex flex-wrap gap-2">
            {preferred.map((skill) => (
              <Badge key={skill} variant="gap">
                {skill}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}
    </Card>
  );
}
