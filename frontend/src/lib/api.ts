/**
 * The single place the frontend talks to the FastAPI backend.
 *
 * Everything here is about turning the many ways a request can fail —
 * offline, backend down, timeout, 400, 502 — into one predictable
 * `ApiError` carrying a sentence we're happy to show a user.
 */

import type { AnalysisResult } from "./types";

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/** Three Gemini calls plus PDF parsing; generous but not unbounded. */
const REQUEST_TIMEOUT_MS = 90_000;

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Pull `detail` out of the backend's error body, whatever shape arrived. */
async function readErrorDetail(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string" && detail.trim()) return detail;
    }
  } catch {
    // Not JSON — fall through to a status-based message.
  }
  return null;
}

function messageForStatus(status: number): string {
  if (status === 413) return "That file is too large. Please upload a PDF under 5 MB.";
  if (status === 504) {
    // The host cut the function off before the AI finished.
    return "The analysis took too long and timed out. Please try again — a shorter job description usually helps.";
  }
  if (status === 429) return "Too many requests right now. Please wait a moment and try again.";
  if (status === 502 || status === 503) {
    return "The AI service is temporarily unavailable. Please try again shortly.";
  }
  if (status >= 500) return "Something went wrong on our end. Please try again.";
  return "We couldn't analyze that. Please check your inputs and try again.";
}

/**
 * Send the resume and job description to POST /analyze.
 *
 * The body is multipart/form-data: that is the only common request format
 * that can carry a binary file and a text field in one request. We build a
 * `FormData` and deliberately do NOT set a Content-Type header — the browser
 * has to set it itself so it can append the multipart boundary string.
 */
export async function analyzeResume(
  resume: File,
  jobDescription: string,
  externalSignal?: AbortSignal,
): Promise<AnalysisResult> {
  const formData = new FormData();
  formData.append("resume", resume);
  formData.append("job_description", jobDescription);

  const timeoutController = new AbortController();
  const timeoutId = setTimeout(() => timeoutController.abort(), REQUEST_TIMEOUT_MS);

  // Abort if either the caller cancels or our timeout fires.
  const signals = [timeoutController.signal];
  if (externalSignal) signals.push(externalSignal);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/analyze`, {
      method: "POST",
      body: formData,
      signal: AbortSignal.any(signals),
    });
  } catch {
    if (externalSignal?.aborted) {
      throw new ApiError("Analysis cancelled.");
    }
    if (timeoutController.signal.aborted) {
      throw new ApiError(
        "The analysis took too long to finish. Please try again — a shorter job description usually helps.",
      );
    }
    // A failed fetch that wasn't aborted means the network or the server is
    // unreachable. The browser deliberately hides the details.
    throw new ApiError(
      "We couldn't reach the analysis service. Please check your connection and try again.",
    );
  } finally {
    clearTimeout(timeoutId);
  }

  if (!response.ok) {
    const detail = await readErrorDetail(response);
    throw new ApiError(detail ?? messageForStatus(response.status), response.status);
  }

  try {
    return (await response.json()) as AnalysisResult;
  } catch {
    throw new ApiError("We received an unexpected response from the server. Please try again.");
  }
}
