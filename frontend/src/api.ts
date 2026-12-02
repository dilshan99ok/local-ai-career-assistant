import type { ApiError, StudioSnapshot, TailoringDraft } from "./types";

export class StudioApiError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

export async function loadStudio(jobId: number): Promise<StudioSnapshot> {
  const response = await fetch(`/api/jobs/${jobId}/studio`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    let payload: ApiError = {
      code: "REQUEST_FAILED",
      message: "The saved job could not be loaded.",
    };
    try {
      payload = (await response.json()) as ApiError;
    } catch {
      // Keep the stable fallback message when the server response is not JSON.
    }
    throw new StudioApiError(payload.code, payload.message);
  }
  return (await response.json()) as StudioSnapshot;
}

async function readError(response: Response): Promise<StudioApiError> {
  try {
    const payload = (await response.json()) as ApiError;
    return new StudioApiError(payload.code, payload.message);
  } catch {
    return new StudioApiError("REQUEST_FAILED", "The tailoring draft could not be updated.");
  }
}

export async function loadDraft(jobId: number): Promise<TailoringDraft | null> {
  const response = await fetch(`/api/jobs/${jobId}/draft`, { headers: { Accept: "application/json" } });
  if (response.status === 404) return null;
  if (!response.ok) throw await readError(response);
  return (await response.json()) as TailoringDraft;
}

export async function createDraft(jobId: number): Promise<TailoringDraft> {
  const response = await fetch(`/api/jobs/${jobId}/draft`, {
    method: "POST",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw await readError(response);
  return (await response.json()) as TailoringDraft;
}

export async function updateSuggestion(
  jobId: number,
  suggestionId: string,
  actionState: "pending" | "accepted" | "rejected",
  editedText?: string,
): Promise<TailoringDraft> {
  const response = await fetch(`/api/jobs/${jobId}/draft/suggestions/${suggestionId}`, {
    method: "PATCH",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ action_state: actionState, edited_text: editedText ?? null }),
  });
  if (!response.ok) throw await readError(response);
  return (await response.json()) as TailoringDraft;
}

export async function discardDraft(jobId: number): Promise<void> {
  const response = await fetch(`/api/jobs/${jobId}/draft`, { method: "DELETE" });
  if (!response.ok) throw await readError(response);
}

export async function downloadDraft(jobId: number): Promise<void> {
  const response = await fetch(`/api/jobs/${jobId}/draft/download`);
  if (!response.ok) throw await readError(response);
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const filename = encodedName ? decodeURIComponent(encodedName) : `job-${jobId}-tailored.docx`;
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
