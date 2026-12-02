import type { ApiError, StudioSnapshot } from "./types";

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
