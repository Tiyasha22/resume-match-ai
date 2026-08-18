import { AlertIcon } from "./ui/icons";

/** Shown while the backend is working. The copy names each stage so a 20-30
 *  second wait feels accounted for rather than stalled. */
export function LoadingPanel() {
  return (
    <section
      role="status"
      aria-live="polite"
      className="rounded-2xl border border-line bg-white p-10 text-center shadow-[0_1px_2px_rgba(44,53,36,0.04)]"
    >
      <span
        className="mx-auto block h-9 w-9 animate-spin rounded-full border-[3px] border-accent border-t-primary"
        aria-hidden="true"
      />
      <p className="mt-5 text-base font-medium text-ink">
        Analyzing your resume against the job requirements...
      </p>
      <p className="mt-2 text-sm text-muted">
        Reading your PDF, extracting the job requirements, and scoring the match. This usually
        takes 15 to 30 seconds.
      </p>
    </section>
  );
}

export function ErrorPanel({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <section
      role="alert"
      className="rounded-2xl border border-[#e4c9c0] bg-[#fdf4f1] p-6 sm:p-7"
    >
      <div className="flex gap-3">
        <AlertIcon className="mt-0.5 h-5 w-5 text-[#9a3f2f]" />
        <div>
          <h3 className="font-semibold text-ink">We couldn&apos;t complete the analysis</h3>
          <p className="mt-1.5 text-sm leading-relaxed text-ink">{message}</p>
          <button
            type="button"
            onClick={onRetry}
            className="mt-4 rounded-lg border border-[#e4c9c0] bg-white px-4 py-2 text-sm font-medium text-ink transition-colors hover:border-[#9a3f2f]"
          >
            Try again
          </button>
        </div>
      </div>
    </section>
  );
}
