import Link from "next/link";
import { Suspense } from "react";

import { StatusTransitionForm } from "@/components/work-items/StatusTransitionForm";
import { getWorkItem, getWorkspace } from "@/lib/acli-api";

type Props = { params: Promise<{ workItemId: string }> };

export default function WorkItemDetailPage({ params }: Props) {
  return <Suspense fallback={<main className="page-content"><h1>Loading work item…</h1></main>}><WorkItemDetailContent params={params} /></Suspense>;
}

async function WorkItemDetailContent({ params }: Props) {
  const { workItemId } = await params;
  const [workspace, result] = await Promise.all([getWorkspace(), getWorkItem(workItemId)]);
  if (!workspace.ok || !result.ok) {
    const reason = !workspace.ok ? workspace.reason : !result.ok ? result.reason : "unavailable";
    return (
      <main className="page-content">
        <Link className="back-link" href="/work-items">← Back to work inbox</Link>
        <div className="page-heading"><p className="eyebrow">WORK ITEM</p><h1>Item unavailable</h1></div>
        <section className="access-card"><div><h2>{reason === "unauthenticated" ? "Sign-in required" : reason === "forbidden" ? "Access denied" : "Work item not found"}</h2><p>This item may not exist in the selected workspace, or your current role cannot view it.</p></div></section>
      </main>
    );
  }

  const item = result.data;
  return (
    <main className="page-content">
      <Link className="back-link" href="/work-items">← Back to work inbox</Link>
      <header className="detail-heading">
        <div>
          <p className="eyebrow">{workspace.data.name} · {item.work_item_number ?? item.id.slice(0, 8)}</p>
          <h1>{item.title ?? item.intent_code.replaceAll("_", " ")}</h1>
          <p className="page-subtitle">{item.item_type.replaceAll("_", " ")} · created {new Date(item.created_at).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })}</p>
        </div>
        <span className={`status-badge status-${item.status.toLowerCase().replaceAll("_", "-")}`}>{item.status.replaceAll("_", " ")}</span>
      </header>

      <div className="detail-grid">
        <section className="content-panel detail-main" aria-labelledby="description-title">
          <div className="panel-heading"><div><p className="eyebrow">WORK ITEM</p><h2 id="description-title">Details</h2></div></div>
          <p className="detail-description">{item.description || "No description has been added."}</p>
          <dl className="detail-facts">
            <div><dt>Intent</dt><dd>{item.intent_code.replaceAll("_", " ")}</dd></div>
            <div><dt>Priority</dt><dd>{item.priority ?? "Not set"}</dd></div>
            <div><dt>Human review</dt><dd>{item.requires_human_review ? "Required" : "Not flagged"}</dd></div>
            <div><dt>Version</dt><dd>{item.row_version}</dd></div>
            <div><dt>Source communication</dt><dd><code>{item.origin_communication_id}</code></dd></div>
          </dl>
        </section>

        <aside className="detail-side">
          <section className="content-panel" aria-labelledby="actions-title">
            <div className="panel-heading"><div><p className="eyebrow">EMPLOYEE ACTION</p><h2 id="actions-title">Update status</h2></div></div>
            <StatusTransitionForm workItemId={item.id} status={item.status} rowVersion={item.row_version} />
          </section>

          <section className="content-panel" aria-labelledby="history-title">
            <div className="panel-heading"><div><p className="eyebrow">AUDIT HISTORY</p><h2 id="history-title">Status changes</h2></div></div>
            {item.history.length === 0 ? <p className="muted-copy">No status changes have been recorded.</p> : (
              <ol className="history-list">
                {item.history.map((event) => (
                  <li key={event.id}>
                    <span className="history-dot" aria-hidden="true" />
                    <div><strong>{event.from_status ? `${event.from_status.replaceAll("_", " ")} → ` : "Created as "}{event.to_status.replaceAll("_", " ")}</strong><time dateTime={event.changed_at}>{new Date(event.changed_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</time>{event.reason && <p>{event.reason}</p>}</div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </aside>
      </div>
    </main>
  );
}
