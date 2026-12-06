"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const navigation = [
  { href: "/", label: "Overview", icon: "◫" },
  { href: "/communications", label: "Communications", icon: "✉" },
  { href: "/work-items", label: "Work inbox", icon: "▤" },
  { href: "/approvals", label: "Approvals", icon: "✓" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="sidebar" aria-label="Main navigation">
      <Link className="brand" href="/" aria-label="ACLI home">
        <span className="brand-mark" aria-hidden="true">A</span>
        <span>acli<span className="brand-period">.</span></span>
      </Link>
      <p className="nav-label">WORKSPACE</p>
      <nav className="nav-list">
        {navigation.map((item) => {
          const active = item.href === "/"
            ? pathname === "/"
            : pathname?.startsWith(item.href) ?? false;
          return (
            <Link
              className={`nav-link${active ? " nav-link-active" : ""}`}
              href={item.href}
              key={item.href}
              aria-current={active ? "page" : undefined}
            >
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="sidebar-footer">
        <div className="sidebar-status-dot" aria-hidden="true" />
        <span>Workspace security active</span>
      </div>
    </aside>
  );
}
