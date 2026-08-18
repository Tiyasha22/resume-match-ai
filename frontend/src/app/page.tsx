"use client";

import { useRef, useState } from "react";

import { Header } from "@/components/Header";
import {
  JobDescriptionInput,
  MIN_JOB_DESCRIPTION_CHARS,
} from "@/components/JobDescriptionInput";
import { ResumeUpload } from "@/components/ResumeUpload";
import { ErrorPanel, LoadingPanel } from "@/components/StatusPanels";
import { ResultsPanel } from "@/components/results/ResultsPanel";
import { analyzeResume, ApiError } from "@/lib/api";
import type { AnalysisResult } from "@/lib/types";

/**
 * One screen, one job. All the state for the tool lives here and is passed
 * down as props, which keeps the data flow easy to follow: nothing is shared
 * through context or a store.
 */
export default function HomePage() {
  const [file, setFile] = useState<File | null>(null);
  const [jobDescription, setJobDescription] = useState("");

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const resultsRef = useRef<HTMLDivElement>(null);

  const jobDescriptionLength = jobDescription.trim().length;
  const canAnalyze =
    file !== null && jobDescriptionLength >= MIN_JOB_DESCRIPTION_CHARS && !isAnalyzing;

  async function handleAnalyze() {
    // Guarding here as well as on the button's `disabled` attribute is what
    // actually prevents a double submission — a fast second click can land
    // before React has re-rendered the disabled state.
    if (!canAnalyze || !file) return;

    setIsAnalyzing(true);
    setError(null);
    setResult(null);

    try {
      const analysis = await analyzeResume(file, jobDescription.trim());
      setResult(analysis);
      // Wait for the results to render before scrolling to them.
      requestAnimationFrame(() =>
        resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }),
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something unexpected went wrong. Please try again.",
      );
    } finally {
      setIsAnalyzing(false);
    }
  }

  return (
    <div className="min-h-screen bg-canvas">
      <Header />

      <main className="mx-auto max-w-5xl px-5 py-10 sm:px-8 sm:py-14">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <ResumeUpload file={file} onFileChange={setFile} disabled={isAnalyzing} />
          <JobDescriptionInput
            value={jobDescription}
            onChange={setJobDescription}
            disabled={isAnalyzing}
          />
        </div>

        <div className="mt-8 flex flex-col items-center gap-3">
          <button
            type="button"
            onClick={handleAnalyze}
            disabled={!canAnalyze}
            className="w-full rounded-xl bg-primary px-8 py-3.5 text-base font-semibold text-white transition-colors hover:bg-primary-dark disabled:cursor-not-allowed disabled:bg-line disabled:text-muted sm:w-auto sm:min-w-64"
          >
            {isAnalyzing ? "Analyzing..." : "Analyze Match"}
          </button>

          {!isAnalyzing && !canAnalyze ? (
            <p className="text-sm text-muted">
              {file === null
                ? "Upload your resume to continue."
                : `Paste at least ${MIN_JOB_DESCRIPTION_CHARS} characters of the job description.`}
            </p>
          ) : null}
        </div>

        <div ref={resultsRef} className="mt-10 scroll-mt-6">
          {isAnalyzing ? <LoadingPanel /> : null}
          {!isAnalyzing && error ? (
            <ErrorPanel message={error} onRetry={() => setError(null)} />
          ) : null}
          {!isAnalyzing && result ? <ResultsPanel result={result} /> : null}
        </div>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto max-w-5xl px-5 py-8 sm:px-8">
          <p className="text-xs leading-relaxed text-muted">
            Match scores are estimates based on the information provided and do not represent an
            employer&apos;s ATS or hiring decision. Your resume is processed in memory to produce
            this analysis and is not stored.
          </p>
        </div>
      </footer>
    </div>
  );
}
