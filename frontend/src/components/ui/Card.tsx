import type { ReactNode } from "react";

/** The one card shell every panel in the app uses: soft border, gentle
 *  rounding, a single restrained shadow. Defined once so spacing stays
 *  consistent everywhere. */
export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-2xl border border-line bg-white p-6 shadow-[0_1px_2px_rgba(44,53,36,0.04)] sm:p-7 ${className}`}
    >
      {children}
    </section>
  );
}

export function CardTitle({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <div className="mb-4">
      <h3 className="text-lg font-semibold tracking-tight text-ink">{children}</h3>
      {hint ? <p className="mt-1 text-sm text-muted">{hint}</p> : null}
    </div>
  );
}
