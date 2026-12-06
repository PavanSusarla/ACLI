"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

export type CreateWorkItemState = {
  message: string;
  success: boolean;
  workItemId?: string;
};

const workItemTypes = new Set([
  "LEAD", "SUPPORT_TICKET", "COMPLAINT", "UPGRADE_OPPORTUNITY", "BUG_REPORT",
  "FEATURE_REQUEST", "CHANGE_REQUEST", "PROJECT_ENQUIRY", "BILLING_REQUEST", "GENERAL_REQUEST",
]);

export async function createWorkItemFromCommunication(
  _previous: CreateWorkItemState,
  formData: FormData,
): Promise<CreateWorkItemState> {
  const communicationId = String(formData.get("communication_id") ?? "");
  const itemType = String(formData.get("item_type") ?? "");
  const intentCode = String(formData.get("intent_code") ?? "").trim().toUpperCase();
  const title = String(formData.get("title") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const requestKey = String(formData.get("request_key") ?? "");
  if (
    !/^[0-9a-f-]{36}$/i.test(communicationId)
    || !workItemTypes.has(itemType)
    || !/^[A-Z][A-Z0-9_]{0,63}$/.test(intentCode)
    || title.length < 1 || title.length > 255
    || description.length > 20_000
    || !/^[0-9a-f-]{36}$/i.test(requestKey)
  ) {
    return { message: "Complete the required fields with valid values.", success: false };
  }

  const cookieStore = await cookies();
  const accessToken = cookieStore.get("acli_access_token")?.value;
  const organizationId = cookieStore.get("acli_organization_id")?.value;
  if (!accessToken || !organizationId) {
    return { message: "Your session has expired. Sign in again.", success: false };
  }

  try {
    const response = await fetch(
      `${process.env.ACLI_API_URL ?? "http://localhost:8000"}/api/v1/work-items`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "X-Organization-ID": organizationId,
          "Content-Type": "application/json",
          "Idempotency-Key": requestKey,
        },
        body: JSON.stringify({
          communication_id: communicationId,
          item_type: itemType,
          intent_code: intentCode,
          title,
          description: description || null,
        }),
        cache: "no-store",
        signal: AbortSignal.timeout(5_000),
      },
    );
    if (response.status === 401) return { message: "Your session has expired. Sign in again.", success: false };
    if (response.status === 403) return { message: "Your role cannot create work items.", success: false };
    if (response.status === 404) return { message: "The source communication is no longer available.", success: false };
    if (response.status === 409) return { message: "This request key was used for different work-item details.", success: false };
    if (!response.ok) return { message: "The work item could not be created.", success: false };
    const created = (await response.json()) as { id: string };
    revalidatePath("/communications");
    revalidatePath("/work-items");
    revalidatePath("/");
    return { message: "Work item created.", success: true, workItemId: created.id };
  } catch {
    return { message: "The ACLI API is unavailable. Try again shortly.", success: false };
  }
}
