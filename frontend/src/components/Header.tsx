import { SparkIcon } from "./ui/icons";

export function Header() {
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto max-w-5xl px-5 py-10 sm:px-8 sm:py-14">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
            ResumeMatch AI
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/40 bg-white px-3 py-1 text-xs font-medium text-muted">
            <SparkIcon className="h-3.5 w-3.5 text-primary-dark" />
            Powered by Gemini
          </span>
        </div>
        <p className="mt-3 max-w-2xl text-base text-muted sm:text-lg">
          See how well your resume matches the job.
        </p>
      </div>
    </header>
  );
}
