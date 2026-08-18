import type { ReactNode } from "react";

type Variant = "match" | "gap" | "keyword";

const styles: Record<Variant, string> = {
  // Found in the resume — the accent colour, reserved for positives.
  match: "border-primary/40 bg-accent/50 text-ink",
  // Not found — deliberately neutral. A missing skill is a gap in the
  // document, not a judgement about the candidate, so it must not look
  // like an error state.
  gap: "border-line bg-surface text-ink",
  keyword: "border-line bg-white text-muted",
};

export function Badge({ children, variant }: { children: ReactNode; variant: Variant }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm ${styles[variant]}`}
    >
      {children}
    </span>
  );
}
