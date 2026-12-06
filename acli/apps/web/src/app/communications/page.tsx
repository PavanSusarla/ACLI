import { randomUUID } from "node:crypto";
import { Suspense } from "react";

import { CommunicationInbox } from "@/components/communications/CommunicationInbox";
import { getCommunications, getWorkspace } from "@/lib/acli-api";

export default function CommunicationsPage() {
  return <Suspense fallback={<main className="page-content"><h1>Loading communications…</h1></main>}><CommunicationsContent /></Suspense>;
}

async function CommunicationsContent() {
  const workspace = await getWorkspace();
  if (!workspace.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">WORKSPACE</p><h1>Communications</h1></div>
        <section className="access-card"><div><h2>Workspace unavailable</h2><p>{workspace.reason === "unauthenticated" ? "Sign in through the configured identity provider to continue." : workspace.reason === "forbidden" ? "Your membership does not grant access to this workspace." : "The ACLI API is unavailable."}</p></div></section>
      </main>
    );
  }
  const result = await getCommunications();
  if (!result.ok) {
    return (
      <main className="page-content">
        <div className="page-heading"><p className="eyebrow">{workspace.data.name}</p><h1>Communications</h1><p className="page-subtitle">Incoming messages and their source text.</p></div>
        <section className="access-card"><div><h2>Communications could not be loaded</h2><p>Your role may not include communication access, or the service is unavailable.</p></div></section>
      </main>
    );
  }
  return (
    <main className="page-content">
      <header className="page-heading">
        <p className="eyebrow">{workspace.data.name}</p>
        <h1>Communications</h1>
        <p className="page-subtitle">Read the source message and create linked work for your team.</p>
      </header>
      <CommunicationInbox
        communications={result.data}
        requestKeys={Object.fromEntries(
          result.data.map((communication) => [communication.communication_id, randomUUID()]),
        )}
      />
    </main>
  );
}
