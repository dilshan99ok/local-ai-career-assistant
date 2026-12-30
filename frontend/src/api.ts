import type { ApiError, Application, ApplicationUpdate, CvDetail, CvLibraryItem, DashboardSummary, DescriptionCorrection, JobAnalysis, JobAnalysisUpdate, JobDetail, JobDetailsOptions, JobIntake, JobIntakeUpdate, JobListResponse, ResearchWorkspace, StudioSnapshot, TailoringDraft } from "./types";

export class StudioApiError extends Error {
  code: string;
  status?: number;

  constructor(code: string, message: string, status?: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

const errorLabels: Record<string, string> = { state_territory: "State", work_mode: "Work arrangement", field: "Field", title: "Job title", company: "Company", location: "Location" };
export function formatApiError(reason: unknown, fallback = "The request could not be completed.", action?: string): string {
  if (reason instanceof Error && !(reason instanceof StudioApiError)) return reason.message || fallback;
  const value: any = reason instanceof StudioApiError ? reason.message : reason;
  if (typeof value === "string" && value.trim()) return value;
  const detail = value?.detail ?? value?.message ?? value;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    return detail.slice(0, 5).map((item: any) => {
      const loc = Array.isArray(item?.loc) ? item.loc.filter((part: unknown) => part !== "body").join(".") : "Request";
      const label = errorLabels[loc.split(".").pop() || ""] || loc || "Request";
      return `${label}: ${item?.msg || item?.message || "Invalid value"}`;
    }).join("\n") || fallback;
  }
  if (typeof detail === "object" && detail) return detail.message || detail.error || fallback;
  if (reason instanceof StudioApiError && reason.status) return `Request failed (HTTP ${reason.status}) while ${action || fallback}`;
  return fallback;
}

// Keep an unavailable local API from making actions look inert for too long.
export const API_REQUEST_TIMEOUT_MS = 5_000;

async function fetchWithTimeout(url: string, init?: RequestInit): Promise<Response> {
  const controller = new AbortController();
  const externalSignal = init?.signal;
  const forwardAbort = () => controller.abort(externalSignal?.reason);
  if (externalSignal?.aborted) forwardAbort();
  else externalSignal?.addEventListener("abort", forwardAbort, { once: true });
  const analysisRequest = init?.method === "POST" && /\/(analysis|confirm|optimise|layout|letter\/generate|company\/(search|lookup|passages))$/.test(url);
  const timeout = globalThis.setTimeout(() => controller.abort("timeout"), analysisRequest ? 60_000 : API_REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (error) {
    if (externalSignal?.aborted) throw error;
    if (controller.signal.aborted) {
      throw new StudioApiError(
        "API_TIMEOUT",
        "The v2 API did not respond. Check that the API is running, then try again.",
      );
    }
    throw new StudioApiError(
      "API_UNAVAILABLE",
      "The v2 API could not be reached. Check that the API is running, then try again.",
    );
  } finally {
    globalThis.clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", forwardAbort);
  }
}

export async function loadStudio(jobId: number): Promise<StudioSnapshot> {
  const response = await fetchWithTimeout(`/api/jobs/${jobId}/studio`, {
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
    throw new StudioApiError(payload.code, formatApiError(payload));
  }
  return (await response.json()) as StudioSnapshot;
}

async function readError(
  response: Response,
  fallbackMessage = "The request could not be completed.",
): Promise<StudioApiError> {
  try {
    const payload = await response.json();
    return new StudioApiError(response.status === 409 ? "REMINDER_CONFLICT" : (payload as ApiError).code, formatApiError(payload, fallbackMessage), response.status);
  } catch {
    return new StudioApiError("REQUEST_FAILED", `Request failed (HTTP ${response.status})`, response.status);
  }
}

export async function jsonRequest<T>(
  url: string,
  init?: RequestInit,
  fallbackMessage = "The request could not be completed.",
): Promise<T> {
  const response = await fetchWithTimeout(url, {
    ...init,
    headers: { Accept: "application/json", ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...init?.headers },
  });
  if (!response.ok) throw await readError(response, fallbackMessage);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function loadJobs(params: { eligibility?: string; search?: string; state?: string; work_mode?: string; status?: string; sort?: string; order?: "asc" | "desc"; field?: string; page?: number; page_size?: number } = {}, signal?: AbortSignal): Promise<JobListResponse> {
  const query = new URLSearchParams(); Object.entries(params).forEach(([key, value]) => { if (value) query.set(key, String(value)); });
  return jsonRequest<JobListResponse>(`/api/jobs${query.size ? `?${query.toString()}` : ""}`, { signal });
}

export function loadCvLibrary(params: { include_archived?: boolean; category?: string } = {}): Promise<CvLibraryItem[]> { const q = new URLSearchParams(); if (params.include_archived) q.set("include_archived", "true"); if (params.category) q.set("category", params.category); return jsonRequest<CvLibraryItem[]>(`/api/cvs${q.size ? `?${q}` : ""}`); }
export function loadCvPool() { return jsonRequest<import("./types").CvPoolItem[]>("/api/cvs/pool"); }
export function loadCvDetail(id: number) { return jsonRequest<import("./types").CvDetail>(`/api/cvs/${id}`); }
export function loadCvPreview(id: number, hideContact = true) { return jsonRequest<{ sections: { name: string; items: { text: string; type: string }[] }[] }>(`/api/cvs/${id}/preview?hide_contact=${hideContact}`); }
export function createCv(file: File, label: string, category: string, makePrimary: boolean) { const body = new FormData(); body.append("file", file); body.append("label", label); body.append("category", category); body.append("make_primary", String(makePrimary)); return jsonRequest<CvDetail>("/api/cvs", { method: "POST", body }); }
export function replaceCv(id: number, file: File) { const body = new FormData(); body.append("file", file); return jsonRequest<CvDetail>(`/api/cvs/${id}/file`, { method: "PUT", body }); }
export function updateCv(id: number, payload: Record<string, unknown>) { return jsonRequest<CvDetail>(`/api/cvs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }); }
export function deleteCv(id: number) { return jsonRequest<void>(`/api/cvs/${id}`, { method: "DELETE" }); }
export async function downloadCv(id: number) {
  const response = await fetchWithTimeout(`/api/cvs/${id}/download`);
  if (!response.ok) throw await readError(response);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = url; link.download = `cv-${id}.docx`;
  document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
}
export function loadResearch(jobId: number): Promise<ResearchWorkspace> { return jsonRequest<ResearchWorkspace>(`/api/jobs/${jobId}/research`); }

export function loadApplications(params: { search?: string; status?: string; sort?: string } = {}, signal?: AbortSignal): Promise<Application[]> {
  const query = new URLSearchParams();
  if (params.search) query.set("search", params.search);
  if (params.status) query.set("status", params.status);
  if (params.sort) query.set("sort", params.sort);
  return jsonRequest<Application[]>(`/api/applications${query.size ? `?${query.toString()}` : ""}`, { signal });
}

export function loadDashboardSummary(signal?: AbortSignal): Promise<DashboardSummary> { return jsonRequest<DashboardSummary>("/api/dashboard/summary", { signal }); }
export function loadHealth(signal?: AbortSignal): Promise<{ status: string; version?: string }> { return jsonRequest<{ status: string; version?: string }>("/api/health", { signal }); }

export function loadApplication(id: number): Promise<Application> { return jsonRequest<Application>(`/api/applications/${id}`); }

export function updateApplication(id: number, payload: ApplicationUpdate): Promise<Application> {
  return jsonRequest<Application>(`/api/applications/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function markFollowedUp(id: number, expectedDate: string): Promise<Application> {
  return jsonRequest<Application>(`/api/applications/${id}/follow-up?expected_date=${encodeURIComponent(expectedDate)}`, { method: "POST" });
}

export function removeFollowUp(id: number, expectedDate: string): Promise<Application> {
  return jsonRequest<Application>(`/api/applications/${id}/follow-up?expected_date=${encodeURIComponent(expectedDate)}`, { method: "DELETE" });
}

export function setReminder(id: number): Promise<Application> { return jsonRequest<Application>(`/api/applications/${id}/reminder`, { method: "POST" }); }
export function removeReminder(id: number): Promise<Application> { return jsonRequest<Application>(`/api/applications/${id}/reminder`, { method: "DELETE" }); }

export async function deleteApplication(id: number): Promise<void> {
  const response = await fetchWithTimeout(`/api/applications/${id}`, { method: "DELETE" });
  if (!response.ok) throw await readError(response);
}

export function loadJob(jobId: number): Promise<JobDetail> {
  return jsonRequest<JobDetail>(`/api/jobs/${jobId}`);
}
export function loadJobDetailsOptions(): Promise<JobDetailsOptions> { return jsonRequest<JobDetailsOptions>("/api/job-details/options"); }
export function detectJobDetails(jobId: number): Promise<Record<string, unknown>> { return jsonRequest<Record<string, unknown>>(`/api/jobs/${jobId}/detect-details`, { method: "POST", body: "{}" }); }
export function applyDetectedDetails(jobId: number, fields: string[], overwrite_user_values: boolean): Promise<JobDetail> { return jsonRequest<JobDetail>(`/api/jobs/${jobId}/apply-detected-details`, { method: "POST", body: JSON.stringify({ fields, overwrite_user_values }) }); }

export function updateJob(jobId: number, payload: Partial<Pick<JobDetail, "title" | "company" | "location" | "work_mode" | "state_territory" | "field">>): Promise<JobDetail> {
  const cleaned = Object.fromEntries(Object.entries(payload).map(([key, value]) => [key, value === "" || value === "Not set" || value === "Not specified" ? null : value]));
  return jsonRequest<JobDetail>(`/api/jobs/${jobId}`, { method: "PATCH", body: JSON.stringify(cleaned) });
}

export function loadJobAnalysis(jobId: number): Promise<JobAnalysis> {
  return jsonRequest<JobAnalysis>(`/api/jobs/${jobId}/analysis`);
}

export function analyseJob(jobId: number): Promise<JobAnalysis> {
  return jsonRequest<JobAnalysis>(`/api/jobs/${jobId}/analysis`, { method: "POST" });
}

export function updateJobAnalysis(jobId: number, payload: JobAnalysisUpdate): Promise<JobAnalysis> {
  return jsonRequest<JobAnalysis>(`/api/jobs/${jobId}/analysis`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function createJobIntake(payload: { input_method: "url" | "text"; source_url?: string; source_text?: string }, signal?: AbortSignal): Promise<JobIntake> {
  return jsonRequest<JobIntake>("/api/job-intakes", { method: "POST", body: JSON.stringify(payload), signal });
}

export function loadJobIntake(intakeId: number): Promise<JobIntake> {
  return jsonRequest<JobIntake>(`/api/job-intakes/${intakeId}`);
}

export function loadDescriptionCorrection(jobId: number): Promise<DescriptionCorrection | null> {
  return fetchWithTimeout(`/api/jobs/${jobId}/description-correction`, { headers: { Accept: "application/json" } }).then(async (response) => {
    if (response.status === 404) return null;
    if (!response.ok) throw await readError(response);
    return (await response.json()) as DescriptionCorrection;
  });
}

export function acceptDescriptionCorrection(jobId: number): Promise<DescriptionCorrection> {
  return jsonRequest<DescriptionCorrection>(`/api/jobs/${jobId}/description-correction/accept`, { method: "POST" });
}

export function analyseJobIntake(intakeId: number, signal?: AbortSignal): Promise<JobIntake> {
  return jsonRequest<JobIntake>(`/api/job-intakes/${intakeId}/analyse`, { method: "POST", signal });
}

export function updateJobIntake(intakeId: number, payload: JobIntakeUpdate): Promise<JobIntake> {
  return jsonRequest<JobIntake>(`/api/job-intakes/${intakeId}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function confirmJobIntake(intakeId: number): Promise<{ job_id: number }> {
  return jsonRequest<{ job_id: number }>(
    `/api/job-intakes/${intakeId}/confirm`,
    { method: "POST" },
    "The job could not be saved. Check that the API is running and try again.",
  );
}

export async function loadDraft(jobId: number): Promise<TailoringDraft | null> {
  const response = await fetchWithTimeout(`/api/jobs/${jobId}/draft`, { headers: { Accept: "application/json" } });
  if (response.status === 404) return null;
  if (!response.ok) throw await readError(response);
  return (await response.json()) as TailoringDraft;
}

export async function createDraft(jobId: number): Promise<TailoringDraft> {
  const response = await fetchWithTimeout(`/api/jobs/${jobId}/draft`, {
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
  const response = await fetchWithTimeout(`/api/jobs/${jobId}/draft/suggestions/${suggestionId}`, {
    method: "PATCH",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ action_state: actionState, edited_text: editedText ?? null }),
  });
  if (!response.ok) throw await readError(response);
  return (await response.json()) as TailoringDraft;
}

export async function discardDraft(jobId: number): Promise<void> {
  const response = await fetchWithTimeout(`/api/jobs/${jobId}/draft`, { method: "DELETE" });
  if (!response.ok) throw await readError(response);
}

export async function downloadDraft(jobId: number, signal?: AbortSignal): Promise<void> {
  const response = await fetch(`/api/jobs/${jobId}/draft/download`, { signal });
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
