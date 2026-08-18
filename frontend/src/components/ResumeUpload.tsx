"use client";

import { useId, useRef, useState, type ChangeEvent, type DragEvent } from "react";

import { Card, CardTitle } from "./ui/Card";
import { CheckIcon, CloseIcon, DocumentIcon, UploadIcon } from "./ui/icons";

export const MAX_FILE_BYTES = 5 * 1024 * 1024;

/**
 * Client-side validation mirrors the backend's rules. It is a convenience,
 * not a security boundary — the backend re-checks everything, because
 * anything running in a browser can be bypassed.
 */
function validateFile(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    return "Only PDF files are supported. Please choose a .pdf file.";
  }
  if (file.size > MAX_FILE_BYTES) {
    return `That file is ${formatSize(file.size)}. Please choose a PDF under 5 MB.`;
  }
  if (file.size === 0) {
    return "That file is empty. Please choose a different file.";
  }
  return null;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

interface Props {
  file: File | null;
  onFileChange: (file: File | null) => void;
  disabled: boolean;
}

export function ResumeUpload({ file, onFileChange, disabled }: Props) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function accept(candidate: File | undefined) {
    if (!candidate) return;
    const problem = validateFile(candidate);
    if (problem) {
      setError(problem);
      onFileChange(null);
      return;
    }
    setError(null);
    onFileChange(candidate);
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    accept(event.target.files?.[0]);
    // Reset so choosing the same file twice in a row still fires onChange.
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    accept(event.dataTransfer.files?.[0]);
  }

  function clearFile() {
    setError(null);
    onFileChange(null);
  }

  return (
    <Card className="flex h-full flex-col">
      <CardTitle hint="PDF only • Max 5 MB">Upload your resume</CardTitle>

      {file ? (
        <div className="rounded-xl border border-primary/40 bg-accent/40 p-4">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-white">
              <CheckIcon className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium text-ink" title={file.name}>
                {file.name}
              </p>
              <p className="mt-0.5 text-sm text-muted">{formatSize(file.size)}</p>
            </div>
            <button
              type="button"
              onClick={clearFile}
              disabled={disabled}
              aria-label={`Remove ${file.name}`}
              className="rounded-lg p-1.5 text-muted transition-colors hover:bg-white hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
            >
              <CloseIcon />
            </button>
          </div>
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            disabled={disabled}
            className="mt-3 text-sm font-medium text-primary-dark underline underline-offset-4 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
          >
            Change file
          </button>
        </div>
      ) : (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex flex-1 flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
            isDragging ? "border-primary bg-accent/40" : "border-line bg-surface/60"
          } ${disabled ? "opacity-60" : ""}`}
        >
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-white text-primary-dark">
            <UploadIcon className="h-5 w-5" />
          </span>
          <p className="mt-4 text-sm text-ink">
            Drag and drop your resume here
          </p>
          <p className="mt-1 text-sm text-muted">or</p>
          <label
            htmlFor={inputId}
            className={`mt-3 inline-flex items-center gap-2 rounded-lg border border-line bg-white px-4 py-2 text-sm font-medium text-ink transition-colors hover:border-primary ${
              disabled ? "pointer-events-none" : "cursor-pointer"
            }`}
          >
            <DocumentIcon />
            Choose a file
          </label>
        </div>
      )}

      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept="application/pdf,.pdf"
        onChange={handleInputChange}
        disabled={disabled}
        className="sr-only"
      />

      {error ? (
        <p role="alert" className="mt-3 text-sm text-[#9a3f2f]">
          {error}
        </p>
      ) : null}
    </Card>
  );
}
