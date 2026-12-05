import type {
  DashboardStats,
  DemoWorkspaceResponse,
  DocumentItem,
  LayoutSuggestion,
  LetterheadTemplate,
  ProcessingJob,
  ProcessingSettings,
  SafeAreaConfig,
  SystemHealth,
  ToolSettings,
} from "@/types/api";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/api/v1";

export function getApiRoot(): string {
  if (API_BASE === "/api/v1") return "";
  return API_BASE.replace(/\/api\/v1$/, "");
}

export function resolveBackendUrl(pathOrUrl: string | null | undefined): string | null {
  if (!pathOrUrl) return null;
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  const root = getApiRoot();
  const normalizedPath = pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`;
  return `${root}${normalizedPath}`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const payload = (await res.json()) as { detail?: string };
      if (payload?.detail) detail = payload.detail;
    } catch {
      // ignore json parse failure
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  // Workspace tool defaults
  getToolSettings: () => request<ToolSettings>("/workspace/settings"),

  updateToolSettings: (payload: Partial<ToolSettings>) =>
    request<ToolSettings>("/workspace/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // System
  health: () => request<SystemHealth>("/system/health"),

  // Templates
  listTemplates: () => request<LetterheadTemplate[]>("/templates"),

  getTemplate: (id: string) => request<LetterheadTemplate>(`/templates/${id}`),

  uploadTemplate: (formData: FormData) =>
    request<LetterheadTemplate>("/templates", { method: "POST", body: formData }),

  updateTemplate: (
    id: string,
    payload: { name?: string; description?: string; is_default?: boolean; safe_area?: SafeAreaConfig }
  ) =>
    request<LetterheadTemplate>(`/templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  duplicateTemplate: (id: string, name?: string) =>
    request<LetterheadTemplate>(`/templates/${id}/duplicate`, {
      method: "POST",
      body: JSON.stringify(name ? { name } : {}),
    }),

  deleteTemplate: (id: string) =>
    request<void>(`/templates/${id}`, { method: "DELETE" }),

  // Documents
  uploadDocument: (formData: FormData) =>
    request<DocumentItem>("/documents/upload", { method: "POST", body: formData }),

  listDocuments: () => request<DocumentItem[]>("/documents"),

  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}`, { method: "DELETE" }),

  // Jobs
  dashboard: () => request<DashboardStats>("/jobs/dashboard"),

  seedDemoWorkspace: () =>
    request<DemoWorkspaceResponse>("/jobs/demo", { method: "POST" }),

  listJobs: (params?: { status?: string; mode?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.mode) qs.set("mode", params.mode);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ProcessingJob[]>(`/jobs${suffix}`);
  },

  getJob: (id: string, signal?: AbortSignal) =>
    request<ProcessingJob>(`/jobs/${id}`, { signal }),

  createJob: (payload: {
    document_id: string;
    processing_mode?: "pdf_overlay" | "smart_reflow";
    settings?: Partial<ProcessingSettings>;
  }) =>
    request<ProcessingJob>("/jobs", { method: "POST", body: JSON.stringify(payload) }),

  createBatchJobs: (payload: {
    document_ids: string[];
    processing_mode?: "pdf_overlay" | "smart_reflow";
    settings?: Partial<ProcessingSettings>;
  }) =>
    request<ProcessingJob[]>("/jobs/batch", { method: "POST", body: JSON.stringify(payload) }),

  updateJobSettings: (
    id: string,
    patch: Partial<ProcessingSettings>,
    reprocess = true,
    signal?: AbortSignal
  ) =>
    request<ProcessingJob>(`/jobs/${id}/settings?reprocess=${reprocess ? "true" : "false"}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
      signal,
    }),

  reprocessJob: (id: string) =>
    request<ProcessingJob>(`/jobs/${id}/process`, { method: "POST" }),

  getJobSuggestions: (id: string) =>
    request<{ suggestions: LayoutSuggestion[] }>(`/jobs/${id}/suggestions`),

  deleteJob: (id: string) => request<void>(`/jobs/${id}`, { method: "DELETE" }),
};
