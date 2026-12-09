// Typed client for the FastAPI backend.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type RunStatus =
  | "submitted" | "planning" | "awaiting_approval" | "executing" | "analysing"
  | "verifying" | "revising" | "generating_report" | "completed"
  | "paused" | "cancelled" | "failed";

export const TERMINAL: RunStatus[] = ["completed", "cancelled", "failed"];

export interface PlanTask {
  title: string;
  objective: string;
  kind: "web" | "market" | "product" | "literature";
}

export interface Run {
  id: string;
  question: string;
  status: RunStatus;
  project_id: string | null;
  brief: string | null;
  plan: PlanTask[] | null;
  report: string | null;
  error: string | null;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
}

export interface RunEvent {
  seq: number;
  run_id: string;
  kind: "status" | "log" | "error";
  message: string;
  data: Record<string, unknown> | null;
  created_at: string;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

export const api = {
  listRuns: () => call<Run[]>("/runs"),
  getRun: (id: string) => call<Run>(`/runs/${id}`),
  events: (id: string, after = 0) => call<RunEvent[]>(`/runs/${id}/events?after=${after}`),
  createRun: (question: string) =>
    call<Run>("/runs", { method: "POST", body: JSON.stringify({ question }) }),
  decide: (id: string, action: "approve" | "edit" | "reject", opts: { feedback?: string; plan?: PlanTask[] } = {}) =>
    call<Run>(`/runs/${id}/decision`, { method: "POST", body: JSON.stringify({ action, ...opts }) }),
  cancel: (id: string) => call<Run>(`/runs/${id}/cancel`, { method: "POST" }),
};

export const STATUS_LABEL: Record<RunStatus, string> = {
  submitted: "Submitted",
  planning: "Planning",
  awaiting_approval: "Awaiting approval",
  executing: "Executing",
  analysing: "Analysing",
  verifying: "Verifying",
  revising: "Revising",
  generating_report: "Writing report",
  completed: "Completed",
  paused: "Paused",
  cancelled: "Cancelled",
  failed: "Failed",
};
