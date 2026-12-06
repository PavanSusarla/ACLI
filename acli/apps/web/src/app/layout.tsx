import type { Metadata } from "next";
import { Suspense } from "react";
import { Sidebar } from "@/components/dashboard/Sidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "ACLI | Communication workspace",
  description: "A secure workspace for communication and work-item operations.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <div className="app-frame">
          <Suspense fallback={<aside className="sidebar" aria-label="Main navigation" />}>
            <Sidebar />
          </Suspense>
          <div className="workspace-shell">{children}</div>
        </div>
      </body>
    </html>
  );
}
