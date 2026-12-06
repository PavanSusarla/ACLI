import Link from "next/link";
import { Suspense } from "react";

import { getDashboardSummary, getWorkItems, getWorkspace } from "@/lib/acli-api";

function AccessMessage({ reason }: { reason: "unauthenticated" | "forbidden" | "unavailable" }) {
  const messages = {
    unauthenticated: {
      title: "Sign-in is not configured",
      text: "Connect an approved OIDC provider to create a secure workspace session.",
    },
    forbidden: {
      title: "Workspace access is restricted",
      text: "Your organization membership does not grant access to this dashboard.",
    },
    unavailable: {
      title: "Workspace data is unavailable",
      text: "The ACLI API could not return current workspace data. Try again shortly.",
    },
  } as const;
  const message = messages[reason];
  return (
    <section className="access-card" aria-labelledby="access-title">
      <div className="access-icon" aria-hidden="true">↗</div>
      <div>
        <h2 id="access-title">{message.title}</h2>
        <p>{message.text}</p>
        {reason === "unauthenticated" && (
          <p className="access-footnote">Identity provider selection is tracked as BD-03.</p>
        )}
      </div>
    </section>
  );
}

function MetricCard({
  label,
  value,
  detail,
  tone = "blue",
}: {
  label: string;
  value: number;
  detail: string;
  tone?: "blue" | "amber" | "red" | "green";
}) {
  return (
    <article className="metric-card">
      <div className="metric-topline">
        <span className="metric-label">{label}</span>
        <span className={`metric-indicator metric-${tone}`} aria-hidden="true" />
      </div>
      <p className="metric-value">{value.toLocaleString("en-IN")}</p>
      <p className="metric-detail">{detail}</p>
    </article>
  );
}

function StatusBadge({ status }: { status: string }) {
  const className = `status-badge status-${status.toLowerCase().replaceAll("_", "-")}`;
  return <span className={className}>{status.replaceAll("_", " ")}</span>;
}

function DashboardUnavailable({
  workspaceName,
  reason,
}: {
  workspaceName: string;
  reason: "unauthenticated" | "forbidden" | "unavailable";
}) {
  return (
    <main className="page-content">
      <div className="page-heading">
        <p className="eyebrow">{workspaceName}</p>
        <h1>Operations overview</h1>
        <p className="page-subtitle">Live operational counts for this workspace.</p>
      </div>
      <AccessMessage reason={reason} />
    </main>
  );
}

export default function Home() {
  return <Suspense fallback={<main className="page-content"><h1>Loading workspace…</h1></main>}><HomeContent /></Suspense>;
}

async function HomeContent() {
  const workspace = await getWorkspace();
  if (!workspace.ok) {
    return (
      <main className="page-content">
        <div className="page-heading">
          <p className="eyebrow">ACLI WORKSPACE</p>
          <h1>Operations overview</h1>
          <p className="page-subtitle">Your communications and work items in one place.</p>
        </div>
        <AccessMessage reason={workspace.reason} />
      </main>
    );
  }

  const [summary, items] = await Promise.all([getDashboardSummary(), getWorkItems()]);
  if (!summary.ok) {
    return <DashboardUnavailable workspaceName={workspace.data.name} reason={summary.reason} />;
  }
  if (!items.ok) {
    return <DashboardUnavailable workspaceName={workspace.data.name} reason={items.reason} />;
  }

  const metrics = summary.data;
  const recentItems = items.data.slice(0, 6);
  return (
    <main className="page-content">
      <header className="page-heading page-heading-row">
        <div>
          <p className="eyebrow">{workspace.data.name}</p>
          <h1>Operations overview</h1>
          <p className="page-subtitle">A current view of work moving through your team.</p>
        </div>
        <Link className="button button-primary" href="/work-items">Open work inbox <span aria-hidden="true">→</span></Link>
      </header>

      <section className="metric-grid" aria-label="Workspace metrics">
        <MetricCard label="Open work items" value={metrics.open_work_items} detail="Across active workflows" />
        <MetricCard label="Critical priority" value={metrics.critical_work_items} detail="Requires fast attention" tone="red" />
        <MetricCard label="Needs review" value={metrics.needs_review} detail="Waiting for an employee" tone="amber" />
        <MetricCard label="Pending approvals" value={metrics.pending_approvals} detail="Human decision required" tone="blue" />
        <MetricCard label="Overdue SLAs" value={metrics.overdue_slas} detail="Past configured deadlines" tone="red" />
        <MetricCard label="Communications" value={metrics.communications_last_7_days} detail="Received in the last 7 days" tone="green" />
      </section>

      <section className="content-panel" aria-labelledby="recent-work-title">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">LATEST ACTIVITY</p>
            <h2 id="recent-work-title">Recent work items</h2>
          </div>
          <Link className="text-link" href="/work-items">View inbox <span aria-hidden="true">→</span></Link>
        </div>
        {recentItems.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon" aria-hidden="true">▤</div>
            <h3>No work items yet</h3>
            <p>New items will appear here after a team member creates them from an incoming communication.</p>
          </div>
        ) : (
          <div className="work-list">
            {recentItems.map((item) => (
              <Link className="work-row" href={`/work-items/${item.id}`} key={item.id}>
                <span className="work-type-mark" aria-hidden="true">{item.item_type.slice(0, 1)}</span>
                <span className="work-row-main">
                  <span className="work-row-title">{item.title ?? item.intent_code.replaceAll("_", " ")}</span>
                  <span className="work-row-meta">{item.work_item_number ?? item.id.slice(0, 8)} · {item.item_type.replaceAll("_", " ")}</span>
                </span>
                <StatusBadge status={item.status} />
                <span className="work-row-date">{new Date(item.updated_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span>
              </Link>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
