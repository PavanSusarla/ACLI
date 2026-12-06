"use client";

import Link from "next/link";
import { useActionState } from "react";

import {
  createWorkItemFromCommunication,
  type CreateWorkItemState,
} from "@/app/communications/actions";

const initialState: CreateWorkItemState = { message: "", success: false };

const types = [
  "LEAD", "SUPPORT_TICKET", "COMPLAINT", "UPGRADE_OPPORTUNITY", "BUG_REPORT",
  "FEATURE_REQUEST", "CHANGE_REQUEST", "PROJECT_ENQUIRY", "BILLING_REQUEST", "GENERAL_REQUEST",
];

export function CreateWorkItemForm({
  communicationId,
  requestKey,
}: {
  communicationId: string;
  requestKey: string;
}) {
  const [state, action, pending] = useActionState(createWorkItemFromCommunication, initialState);

  return (
    <form action={action} className="create-work-form">
      <input type="hidden" name="communication_id" value={communicationId} />
      <input type="hidden" name="request_key" value={requestKey} />
      <div className="create-work-grid">
        <label className="field-label">Work-item type
          <select className="form-control" name="item_type" defaultValue="GENERAL_REQUEST">
            {types.map((type) => <option key={type} value={type}>{type.replaceAll("_", " ")}</option>)}
          </select>
        </label>
        <label className="field-label">Intent code
          <input className="form-control" name="intent_code" defaultValue="GENERAL_ENQUIRY" maxLength={64} required />
        </label>
      </div>
      <label className="field-label">Title
        <input className="form-control" name="title" maxLength={255} required />
      </label>
      <label className="field-label">Description <span className="muted-copy">(optional)</span>
        <textarea className="form-control create-description" name="description" maxLength={20_000} rows={3} />
      </label>
      <div className="form-row create-work-footer">
        <button className="button button-primary" type="submit" disabled={pending || !requestKey}>
          {pending ? "Creating…" : "Create work item"}
        </button>
        {state.success && state.workItemId && <Link className="text-link" href={`/work-items/${state.workItemId}`}>Open item →</Link>}
      </div>
      <p aria-live="polite" className={state.success ? "form-message success-message" : "form-message error-message"}>{state.message}</p>
    </form>
  );
}
