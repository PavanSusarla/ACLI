import Link from "next/link";
import { Suspense } from "react";

import { ApprovalDecisionForm } from "@/components/approvals/ApprovalDecisionForm";
import { getApprovals, getWorkspace } from "@/lib/acli-api";

export default function ApprovalsPage() {
  return <Suspense fallback={<main className="page-content"><h1>Loading approvals…</h1></main>}><ApprovalsContent /></Suspense>;
}

async function ApprovalsContent() {
  const workspace = await getWorkspace();
  if (!workspace.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">WORKSPACE</p><h1>Approvals</h1></div>
        <section className="access-card"><div><h2>Workspace unavailable</h2><p>{workspace.reason === "unauthenticated" ? "Sign in through the configured identity provider to continue." : workspace.reason === "forbidden" ? "Your membership does not grant access to this workspace." : "The ACLI API is unavailable."}</p></div></section>
      </main>
    );
  }
  const result = await getApprovals();
  if (!result.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">{workspace.data.name}</p><h1>Approvals</h1></div>
        <section className="access-card"><div><h2>Approvals could not be loaded</h2><p>Your role may not include approval access, or the service is unavailable.</p></div></section>
      </main>
    );
  }

  return (
    <main className="page-content">
      <header className="page-heading">
        <p className="eyebrow">{workspace.data.name}</p>
        <h1>Approvals</h1>
        <p className="page-subtitle">Review a specific action version and record a human decision.</p>
      </header>
      {result.data.length === 0 ? (
        <section className="content-panel empty-state">
          <div className="empty-state-icon" aria-hidden="true">✓</div>
          <h2>No pending approvals</h2>
          <p>New approval requests will appear here when a work item needs a human decision.</p>
        </section>
      ) : (
        <section className="approval-list" aria-label="Pending approvals">
          {result.data.map((approval) => (
            <article className="content-panel approval-card" key={approval.id}>
              <div className="approval-card-heading">
                <div>
                  <p className="eyebrow">{approval.action_type.replaceAll("_", " ")} · VERSION {approval.action_version}</p>
                  <h2>Action awaiting review</h2>
                  <p className="page-subtitle">Requested {new Date(approval.requested_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</p>
                </div>
                <Link className="text-link" href={`/work-items/${approval.work_item_id}`}>View work item →</Link>
              </div>
              <dl className="approval-payload">
                {Object.entries(approval.action_payload).map(([key, value]) => (
                  <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{String(value)}</dd></div>
                ))}
              </dl>
              <ApprovalDecisionForm approvalId={approval.id} actionVersion={approval.action_version} />
            </article>
          ))}
        </section>
      )}
    </main>
  );
}
