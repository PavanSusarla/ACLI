"use client";

import { useMemo, useState } from "react";

import { CreateWorkItemForm } from "@/components/communications/CreateWorkItemForm";
import type { Communication } from "@/lib/acli-api";

export function CommunicationInbox({
  communications,
  requestKeys,
}: {
  communications: Communication[];
  requestKeys: Record<string, string>;
}) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase();
    if (!normalized) return communications;
    return communications.filter((item) =>
      [item.subject, item.sender_name, item.sender_email, item.company, item.message_text]
        .some((value) => value?.toLocaleLowerCase().includes(normalized)),
    );
  }, [communications, query]);

  return (
    <section className="content-panel" aria-label="Incoming communications">
      <div className="inbox-toolbar">
        <div><h2>Incoming communications</h2><p>{filtered.length} of {communications.length} shown · newest first</p></div>
        <label className="search-field">
          <span className="sr-only">Search communications</span>
          <span aria-hidden="true">⌕</span>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search messages" type="search" />
        </label>
      </div>
      {filtered.length === 0 ? (
        <div className="empty-state"><div className="empty-state-icon" aria-hidden="true">⌕</div><h3>{query ? "No matching messages" : "No communications yet"}</h3><p>{query ? "Try another sender, company, or phrase." : "Newly received communications will appear in this inbox."}</p></div>
      ) : (
        <div className="communication-list">
          {filtered.map((item) => (
            <article className="communication-card" key={item.communication_id}>
              <div className="communication-topline">
                <div className="communication-sender">
                  <span className="communication-avatar" aria-hidden="true">{(item.sender_name || item.company || "?").slice(0, 1).toUpperCase()}</span>
                  <div><h3>{item.sender_name || item.company || "Unknown sender"}</h3><p>{[item.sender_email, item.company].filter(Boolean).join(" · ") || item.channel.replaceAll("_", " ")}</p></div>
                </div>
                <time dateTime={item.received_at}>{new Date(item.received_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</time>
              </div>
              <p className="communication-subject">{item.subject || "No subject"}</p>
              <p className="communication-preview">{item.message_text}</p>
              <div className="communication-footer">
                <span className="processing-pill">{item.processing_status.replaceAll("_", " ")}</span>
                <details className="create-work-details">
                  <summary>Create work item</summary>
                  <div className="create-work-panel">
                    <CreateWorkItemForm
                      communicationId={item.communication_id}
                      requestKey={requestKeys[item.communication_id]}
                    />
                  </div>
                </details>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
