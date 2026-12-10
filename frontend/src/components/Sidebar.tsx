"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import LastUpdated from "./LastUpdated";

const ITEMS = [
  {
    href: "/",
    label: "Projects",
    match: (p: string) => p === "/" || p.startsWith("/projects") || p.startsWith("/runs") || p.startsWith("/source"),
  },
  { href: "/incidents", label: "Incidents", match: (p: string) => p.startsWith("/incidents") },
  { href: "/whatif", label: "What-if Lab", match: (p: string) => p.startsWith("/whatif") },
];

export default function Sidebar() {
  return <SidebarView path={usePathname() ?? "/"} />;
}

/** path=null: prerender fallback (no item highlighted until the URL is known). */
export function SidebarView({ path }: { path: string | null }) {
  return (
    <aside className="sidebar">
      <Link href="/" className="brand">
        <span className="brand-mark" aria-hidden>
          RF
        </span>
        RoboForge
      </Link>
      <nav aria-label="main">
        {ITEMS.map((i) => (
          <Link key={i.href} href={i.href} aria-current={path !== null && i.match(path) ? "page" : undefined}>
            {i.label}
          </Link>
        ))}
        <span className="soon" title="RAG question answering starts at stage S5">
          Ask <small>S5, not built</small>
        </span>
      </nav>
      <div className="side-foot">
        <LastUpdated />
        <div>read-only · committed files only</div>
      </div>
    </aside>
  );
}
