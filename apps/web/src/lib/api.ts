import type {
  AnalysisResult,
  AnalyticsResponse,
  DiagnosisFeedback,
  DiffResponse,
  FailureCategory,
  FeedbackVerdict,
  FleetDigest,
  GithubIssue,
  IncidentDetail,
  IncidentListResponse,
  IncidentNote,
  IncidentReport,
  IncidentSummary,
  NearMissResponse,
  RulesResponse,
  TriageState,
  UploadResponse,
} from "@blackbox/schemas";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Auth header for deployments with BLACKBOX_API_TOKENS configured.
 * Note this is a public (build-time) value: it keeps strangers on the
 * network out of the API, it does not hide the token from app users.
 */
function authHeaders(): Record<string, string> {
  const token = process.env.NEXT_PUBLIC_BLACKBOX_API_TOKEN;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: "application/json", ...authHeaders() },
    });
  } catch {
    throw new ApiError(
      `Cannot reach the BlackBox API at ${API_BASE}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    let detail: unknown;
    try {
      detail = await response.json();
    } catch {
      detail = undefined;
    }
    throw new ApiError(
      `API request failed (${response.status})`,
      response.status,
      detail,
    );
  }
  return (await response.json()) as T;
}

export interface IncidentListParams {
  robot_id?: string;
  facility?: string;
  severity?: string;
  outcome?: string;
  failure_category?: string;
  start_after?: string;
  start_before?: string;
  q?: string;
  triage?: string;
  limit?: number;
  offset?: number;
}

function listQuery(params: IncidentListParams): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  return query.toString() ? `?${query.toString()}` : "";
}

export function fetchIncidents(
  params: IncidentListParams = {},
): Promise<IncidentListResponse> {
  return request<IncidentListResponse>(`/api/incidents${listQuery(params)}`);
}

/** URL for the CSV download of the (filtered) incident list. */
export function incidentsExportUrl(
  params: IncidentListParams = {},
): string {
  const rest = { ...params };
  delete rest.limit;
  delete rest.offset;
  return `${API_BASE}/api/incidents/export.csv${listQuery(rest)}`;
}

export function fetchIncidentDetail(id: string): Promise<IncidentDetail> {
  return request<IncidentDetail>(`/api/incidents/${encodeURIComponent(id)}`);
}

export function fetchAnalysis(id: string): Promise<AnalysisResult> {
  return request<AnalysisResult>(
    `/api/incidents/${encodeURIComponent(id)}/analysis`,
  );
}

export function fetchReport(id: string): Promise<IncidentReport> {
  return request<IncidentReport>(
    `/api/incidents/${encodeURIComponent(id)}/report`,
  );
}

export function fetchGithubIssue(
  id: string,
  repo?: string,
): Promise<GithubIssue> {
  const suffix = repo ? `?repo=${encodeURIComponent(repo)}` : "";
  return request<GithubIssue>(
    `/api/incidents/${encodeURIComponent(id)}/github-issue${suffix}`,
  );
}

/**
 * Move an incident's triage state; resolves to the server-stamped
 * transition time (null if the server did not report one).
 */
export async function setTriage(
  id: string,
  state: TriageState,
): Promise<string | null> {
  const response = await fetch(
    `${API_BASE}/api/incidents/${encodeURIComponent(id)}/triage`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ state }),
    },
  );
  if (!response.ok) {
    throw new ApiError(
      `Triage update failed (${response.status})`,
      response.status,
    );
  }
  try {
    const body = (await response.json()) as {
      triage_updated_at: string | null;
    };
    return body.triage_updated_at;
  } catch {
    return null;
  }
}

export async function addNote(
  id: string,
  body: { text: string; author?: string },
): Promise<IncidentNote> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}/api/incidents/${encodeURIComponent(id)}/notes`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify(body),
      },
    );
  } catch {
    throw new ApiError(
      `Cannot reach the BlackBox API at ${API_BASE}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    throw new ApiError(`Note rejected (${response.status})`, response.status);
  }
  return (await response.json()) as IncidentNote;
}

export async function deleteNote(id: string, noteId: number): Promise<void> {
  const response = await fetch(
    `${API_BASE}/api/incidents/${encodeURIComponent(id)}/notes/${noteId}`,
    { method: "DELETE", headers: authHeaders() },
  );
  if (!response.ok) {
    throw new ApiError(
      `Note delete failed (${response.status})`,
      response.status,
    );
  }
}

/** Past incidents sharing this one's failure signature. */
export function fetchSimilar(id: string): Promise<IncidentSummary[]> {
  return request<IncidentSummary[]>(
    `/api/incidents/${encodeURIComponent(id)}/similar`,
  );
}

export function fetchAnalytics(window?: {
  start_after?: string;
  start_before?: string;
}): Promise<AnalyticsResponse> {
  const query = new URLSearchParams();
  if (window?.start_after) query.set("start_after", window.start_after);
  if (window?.start_before) query.set("start_before", window.start_before);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<AnalyticsResponse>(`/api/analytics${suffix}`);
}

/** Successful runs that tripped a rule-level danger signal. */
export function fetchNearMisses(): Promise<NearMissResponse> {
  return request<NearMissResponse>("/api/near-misses");
}

/** The fleet digest for the last `days` days. */
export function fetchDigest(days: number): Promise<FleetDigest> {
  return request<FleetDigest>(`/api/digest?days=${days}`);
}

/** Every analysis rule the server runs, built-in and plug-in alike. */
export function fetchRules(): Promise<RulesResponse> {
  return request<RulesResponse>("/api/rules");
}

export function fetchDiff(
  id: string,
  baselineId: string,
): Promise<DiffResponse> {
  return request<DiffResponse>(
    `/api/incidents/${encodeURIComponent(id)}/diff/${encodeURIComponent(baselineId)}`,
  );
}

export interface UploadFieldError {
  field: string;
  error: string;
}

/** Shape of the 422 detail returned by the upload endpoint. */
export interface UploadErrorDetail {
  message: string;
  errors: UploadFieldError[];
}

export async function uploadIncident(
  file: File,
  metadata?: string,
): Promise<UploadResponse> {
  const form = new FormData();
  form.append("file", file);
  if (metadata && metadata.trim()) form.append("metadata", metadata.trim());

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/incidents/upload`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
  } catch {
    throw new ApiError(
      `Cannot reach the BlackBox API at ${API_BASE}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    let detail: unknown;
    try {
      detail = (await response.json()).detail;
    } catch {
      detail = undefined;
    }
    throw new ApiError(
      `Upload rejected (${response.status})`,
      response.status,
      detail,
    );
  }
  return (await response.json()) as UploadResponse;
}

export async function submitFeedback(
  id: string,
  body: {
    verdict: FeedbackVerdict;
    actual_category?: FailureCategory;
    note?: string;
  },
): Promise<DiagnosisFeedback> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}/api/incidents/${encodeURIComponent(id)}/feedback`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify(body),
      },
    );
  } catch {
    throw new ApiError(
      `Cannot reach the BlackBox API at ${API_BASE}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    throw new ApiError(
      `Feedback rejected (${response.status})`,
      response.status,
    );
  }
  return (await response.json()) as DiagnosisFeedback;
}

export async function deleteIncident(id: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}/api/incidents/${encodeURIComponent(id)}`,
      { method: "DELETE", headers: authHeaders() },
    );
  } catch {
    throw new ApiError(
      `Cannot reach the BlackBox API at ${API_BASE}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    throw new ApiError(`Delete failed (${response.status})`, response.status);
  }
}
