"use client";

import { useId } from "react";

import { Card, CardTitle } from "./ui/Card";

export const MIN_JOB_DESCRIPTION_CHARS = 100;
export const MAX_JOB_DESCRIPTION_CHARS = 20_000;

interface Props {
  value: string;
  onChange: (value: string) => void;
  disabled: boolean;
}

export function JobDescriptionInput({ value, onChange, disabled }: Props) {
  const textareaId = useId();
  const length = value.trim().length;
  const tooShort = length > 0 && length < MIN_JOB_DESCRIPTION_CHARS;

  return (
    <Card className="flex h-full flex-col">
      <CardTitle hint="Include the requirements and responsibilities for the best results.">
        Job description
      </CardTitle>

      <label htmlFor={textareaId} className="sr-only">
        Job description
      </label>
      <textarea
        id={textareaId}
        value={value}
        onChange={(event) => onChange(event.target.value.slice(0, MAX_JOB_DESCRIPTION_CHARS))}
        disabled={disabled}
        rows={14}
        placeholder="Paste the complete job description here..."
        className="min-h-56 flex-1 resize-y rounded-xl border border-line bg-surface/60 p-4 text-sm leading-relaxed text-ink placeholder:text-muted/70 focus:border-primary focus:bg-white focus:outline-none disabled:opacity-60"
      />

      <div className="mt-3 flex items-baseline justify-between gap-4 text-sm">
        <span className={tooShort ? "text-muted" : "text-transparent"} aria-live="polite">
          {tooShort ? `${MIN_JOB_DESCRIPTION_CHARS - length} more characters needed` : "."}
        </span>
        <span className="tabular-nums text-muted">
          {length.toLocaleString()} / {MAX_JOB_DESCRIPTION_CHARS.toLocaleString()}
        </span>
      </div>
    </Card>
  );
}
