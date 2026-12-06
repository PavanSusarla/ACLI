import { cookies } from "next/headers";

const API_BASE_URL = process.env.ACLI_API_URL ?? "http://localhost:8000";

export type WorkItem = {
  id: string;
  work_item_number: string | null;
  item_type: string;
  status: string;
  priority: string | null;
  intent_code: string;
  confidence: number | null;
  title: string | null;
  description: string | null;
  origin_communication_id: string;
  customer_id: string | null;
  requires_human_review: boolean;
  row_version: number;
  created_at: string;
  updated_at: string;
};

export type DashboardSummary = {
  open_work_items: number;
  critical_work_items: number;
  needs_review: number;
  pending_approvals: number;
  overdue_slas: number;
  communications_last_7_days: number;
};

export type Workspace = {
  id: string;
  name: string;
  slug: string;
  membership_status: string;
  is_organization_admin: boolean;
};

export type Approval = {
  id: string;
  work_item_id: string;
  action_version: number;
  action_type: string;
  action_payload: Record<string, unknown>;
  status: string;
  requested_by_membership_id: string;
  decided_by_membership_id: string | null;
  decision_comment: string | null;
  requested_at: string;
  expires_at: string | null;
  decided_at: string | null;
};

export type Communication = {
  communication_id: string;
  received_at: string;
  channel: string;
  subject: string | null;
  sender_name: string | null;
  sender_email: string | null;
  company: string | null;
  message_text: string;
  processing_status: string;
};

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; reason: "unauthenticated" | "forbidden" | "unavailable" };

async function authorizedGet<T>(path: string): Promise<ApiResult<T>> {
  const cookieStore = await cookies();
  const accessToken = cookieStore.get("acli_access_token")?.value;
  const organizationId = cookieStore.get("acli_organization_id")?.value;
  if (!accessToken || !organizationId) {
    return { ok: false, reason: "unauthenticated" };
  }

  try {
    const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "X-Organization-ID": organizationId,
        Accept: "application/json",
      },
      cache: "no-store",
      signal: AbortSignal.timeout(5_000),
    });
    if (response.status === 401) return { ok: false, reason: "unauthenticated" };
    if (response.status === 403) return { ok: false, reason: "forbidden" };
    if (!response.ok) return { ok: false, reason: "unavailable" };
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export function getWorkspace() {
  return authorizedGet<Workspace>("/organizations/current");
}

export function getDashboardSummary() {
  return authorizedGet<DashboardSummary>("/dashboard/summary");
}

export function getWorkItems() {
  return authorizedGet<WorkItem[]>("/work-items?limit=50");
}

export function getWorkItem(id: string) {
  if (!/^[0-9a-f-]{36}$/i.test(id)) {
    return Promise.resolve({ ok: false, reason: "unavailable" } as const);
  }
  return authorizedGet<WorkItem & { history: Array<{ id: string; from_status: string | null; to_status: string; reason: string | null; changed_at: string }> }>(
    `/work-items/${encodeURIComponent(id)}`,
  );
}

export function getApprovals() {
  return authorizedGet<Approval[]>("/approvals?status=pending");
}

export function getCommunications() {
  return authorizedGet<Communication[]>("/communications/inbox?limit=50");
}
