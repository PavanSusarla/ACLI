"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

export type StatusActionState = { message: string; success: boolean };

const allowedStatuses = new Set([
  "OPEN",
  "IN_PROGRESS",
  "WAITING_CUSTOMER",
  "WAITING_INTERNAL",
  "RESOLVED",
  "CLOSED",
  "REOPENED",
]);

export async function updateWorkItemStatus(
  _previous: StatusActionState,
  formData: FormData,
): Promise<StatusActionState> {
  const workItemId = String(formData.get("work_item_id") ?? "");
  const status = String(formData.get("status") ?? "");
  const rawVersion = Number(formData.get("row_version"));
  const reason = String(formData.get("reason") ?? "").trim();
  if (!/^[0-9a-f-]{36}$/i.test(workItemId) || !allowedStatuses.has(status) || !Number.isInteger(rawVersion) || rawVersion < 1 || reason.length > 2_000) {
    return { message: "This status update is invalid.", success: false };
  }

  const cookieStore = await cookies();
  const accessToken = cookieStore.get("acli_access_token")?.value;
  const organizationId = cookieStore.get("acli_organization_id")?.value;
  if (!accessToken || !organizationId) {
    return { message: "Your session has expired. Sign in again.", success: false };
  }

  try {
    const response = await fetch(
      `${process.env.ACLI_API_URL ?? "http://localhost:8000"}/api/v1/work-items/${workItemId}/status`,
      {
        method: "PATCH",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "X-Organization-ID": organizationId,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          status,
          expected_row_version: rawVersion,
          reason: reason || undefined,
        }),
        cache: "no-store",
        signal: AbortSignal.timeout(5_000),
      },
    );
    if (response.status === 401) return { message: "Your session has expired. Sign in again.", success: false };
    if (response.status === 403) return { message: "You do not have permission to update this item.", success: false };
    if (response.status === 409) return { message: "This item changed elsewhere. Refresh before trying again.", success: false };
    if (!response.ok) return { message: "The status could not be updated.", success: false };
  } catch {
    return { message: "The ACLI API is unavailable. Try again shortly.", success: false };
  }

  revalidatePath("/work-items");
  revalidatePath(`/work-items/${workItemId}`);
  revalidatePath("/");
  return { message: "Status updated.", success: true };
}
