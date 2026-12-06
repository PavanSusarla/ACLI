"use client";

import { useActionState } from "react";

import { updateWorkItemStatus } from "@/app/work-items/actions";

const transitions: Record<string, string[]> = {
  NEW: ["OPEN"],
  NEEDS_REVIEW: ["OPEN"],
  OPEN: ["IN_PROGRESS", "WAITING_CUSTOMER", "WAITING_INTERNAL", "RESOLVED"],
  IN_PROGRESS: ["WAITING_CUSTOMER", "WAITING_INTERNAL", "RESOLVED"],
  WAITING_CUSTOMER: ["OPEN", "IN_PROGRESS", "RESOLVED"],
  WAITING_INTERNAL: ["OPEN", "IN_PROGRESS", "RESOLVED"],
  RESOLVED: ["CLOSED", "REOPENED"],
  CLOSED: ["REOPENED"],
  REOPENED: ["OPEN", "IN_PROGRESS"],
};

const initialState = { message: "", success: false };

export function StatusTransitionForm({
  workItemId,
  status,
  rowVersion,
}: {
  workItemId: string;
  status: string;
  rowVersion: number;
}) {
  const [state, action, pending] = useActionState(updateWorkItemStatus, initialState);
  const choices = transitions[status] ?? [];

  if (choices.length === 0) {
    return <p className="muted-copy">This item is in a terminal state.</p>;
  }

  return (
    <form action={action} className="transition-form">
      <input type="hidden" name="work_item_id" value={workItemId} />
      <input type="hidden" name="row_version" value={rowVersion} />
      <label className="field-label" htmlFor="next-status">Move work item to</label>
      <div className="form-row">
        <select className="form-control" id="next-status" name="status" defaultValue={choices[0]}>
          {choices.map((choice) => (
            <option key={choice} value={choice}>{choice.replaceAll("_", " ")}</option>
          ))}
        </select>
        <button className="button button-primary" type="submit" disabled={pending}>
          {pending ? "Saving…" : "Update status"}
        </button>
      </div>
      {choices.includes("REOPENED") && (
        <label className="field-label" htmlFor="transition-reason">
          Reason <span className="muted-copy">(required when reopening)</span>
          <input className="form-control reason-input" id="transition-reason" maxLength={2_000} name="reason" />
        </label>
      )}
      <p aria-live="polite" className={state.success ? "form-message success-message" : "form-message error-message"}>
        {state.message}
      </p>
    </form>
  );
}
