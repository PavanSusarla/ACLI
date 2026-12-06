import Link from "next/link";
import { Suspense } from "react";

import { getWorkItems, getWorkspace } from "@/lib/acli-api";

function StatusBadge({ status }: { status: string }) {
  return <span className={`status-badge status-${status.toLowerCase().replaceAll("_", "-")}`}>{status.replaceAll("_", " ")}</span>;
}

export default function WorkItemsPage() {
  return <Suspense fallback={<main className="page-content"><h1>Loading work items…</h1></main>}><WorkItemsContent /></Suspense>;
}

async function WorkItemsContent() {
  const workspace = await getWorkspace();
  if (!workspace.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">WORKSPACE</p><h1>Work inbox</h1></div>
        <section className="access-card"><div><h2>Workspace unavailable</h2><p>{workspace.reason === "unauthenticated" ? "Sign in through the configured identity provider to continue." : workspace.reason === "forbidden" ? "Your membership does not grant access to this workspace." : "The ACLI API is unavailable."}</p></div></section>
      </main>
    );
  }
  const result = await getWorkItems();
  if (!result.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">{workspace.data.name}</p><h1>Work inbox</h1></div>
        <section className="access-card"><div><h2>Items could not be loaded</h2><p>Check your work-item permissions or try again later.</p></div></section>
      </main>
    );
  }

  return (
    <main className="page-content">
      <header className="page-heading">
        <p className="eyebrow">{workspace.data.name}</p>
        <h1>Work inbox</h1>
        <p className="page-subtitle">Review, assign, and move work through its lifecycle.</p>
      </header>
      <section className="content-panel" aria-label="Work items">
        <div className="list-toolbar">
          <div><h2>All work items</h2><p>{result.data.length} loaded · newest first</p></div>
          <span className="toolbar-pill">Live data</span>
        </div>
        {result.data.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon" aria-hidden="true">▤</div>
            <h3>Your inbox is clear</h3>
            <p>Work items created from workspace communications will appear here.</p>
          </div>
        ) : (
          <div className="table-scroll">
            <table className="work-table">
              <thead><tr><th scope="col">Work item</th><th scope="col">Type</th><th scope="col">Priority</th><th scope="col">Status</th><th scope="col">Updated</th></tr></thead>
              <tbody>
                {result.data.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <Link className="table-primary-link" href={`/work-items/${item.id}`}>
                        {item.title ?? item.intent_code.replaceAll("_", " ")}
                      </Link>
                      <span className="table-secondary">{item.work_item_number ?? item.id.slice(0, 8)}</span>
                    </td>
                    <td>{item.item_type.replaceAll("_", " ")}</td>
                    <td>{item.priority ? <span className={`priority-text priority-${item.priority.toLowerCase()}`}>{item.priority}</span> : <span className="muted-copy">Unassigned</span>}</td>
                    <td><StatusBadge status={item.status} /></td>
                    <td>{new Date(item.updated_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {result.data.length === 50 && <p className="list-footnote">Showing the newest 50 items.</p>}
      </section>
    </main>
  );
}
