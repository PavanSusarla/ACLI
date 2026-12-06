"use client";

import { useActionState } from "react";

import { decideApproval } from "@/app/approvals/actions";

const initialState = { message: "", success: false };

export function ApprovalDecisionForm({ approvalId, actionVersion }: { approvalId: string; actionVersion: number }) {
  const [state, action, pending] = useActionState(decideApproval, initialState);
  return (
    <form action={action} className="approval-decision-form">
      <input type="hidden" name="approval_id" value={approvalId} />
      <input type="hidden" name="action_version" value={actionVersion} />
      <label className="field-label" htmlFor={`approval-comment-${approvalId}`}>Decision note <span className="muted-copy">(optional)</span></label>
      <textarea className="form-control approval-comment" id={`approval-comment-${approvalId}`} name="comment" maxLength={2_000} rows={2} />
      <div className="form-row approval-buttons">
        <button className="button button-secondary" name="decision" value="rejected" type="submit" disabled={pending}>{pending ? "Saving…" : "Reject"}</button>
        <button className="button button-primary" name="decision" value="approved" type="submit" disabled={pending}>{pending ? "Saving…" : "Approve"}</button>
      </div>
      <p aria-live="polite" className={state.success ? "form-message success-message" : "form-message error-message"}>{state.message}</p>
    </form>
  );
}
