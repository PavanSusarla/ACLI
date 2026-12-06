"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";

export type ApprovalActionState = { message: string; success: boolean };

export async function decideApproval(
  _previous: ApprovalActionState,
  formData: FormData,
): Promise<ApprovalActionState> {
  const approvalId = String(formData.get("approval_id") ?? "");
  const decision = String(formData.get("decision") ?? "");
  const actionVersion = Number(formData.get("action_version"));
  const comment = String(formData.get("comment") ?? "").trim();
  if (!/^[0-9a-f-]{36}$/i.test(approvalId) || !["approved", "rejected"].includes(decision) || !Number.isInteger(actionVersion) || actionVersion < 1 || comment.length > 2_000) {
    return { message: "This approval decision is invalid.", success: false };
  }

  const cookieStore = await cookies();
  const accessToken = cookieStore.get("acli_access_token")?.value;
  const organizationId = cookieStore.get("acli_organization_id")?.value;
  if (!accessToken || !organizationId) {
    return { message: "Your session has expired. Sign in again.", success: false };
  }

  try {
    const response = await fetch(
      `${process.env.ACLI_API_URL ?? "http://localhost:8000"}/api/v1/approvals/${approvalId}/decision`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "X-Organization-ID": organizationId,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          decision,
          expected_action_version: actionVersion,
          comment: comment || undefined,
        }),
        cache: "no-store",
        signal: AbortSignal.timeout(5_000),
      },
    );
    if (response.status === 401) return { message: "Your session has expired. Sign in again.", success: false };
    if (response.status === 403) return { message: "Your role cannot decide this approval.", success: false };
    if (response.status === 409) return { message: "This approval changed elsewhere. Refresh the list.", success: false };
    if (!response.ok) return { message: "The decision could not be saved.", success: false };
  } catch {
    return { message: "The ACLI API is unavailable. Try again shortly.", success: false };
  }

  revalidatePath("/approvals");
  revalidatePath("/");
  return { message: `Approval ${decision}.`, success: true };
}
