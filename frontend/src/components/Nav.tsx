"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const ITEMS = [
  {
    href: "/",
    label: "Projects",
    match: (p: string) => p === "/" || p.startsWith("/projects") || p.startsWith("/runs") || p.startsWith("/source"),
  },
  { href: "/incidents", label: "Incidents", match: (p: string) => p.startsWith("/incidents") },
  { href: "/whatif", label: "What-if Lab", match: (p: string) => p.startsWith("/whatif") },
  { href: "/ask", label: "Ask", match: (p: string) => p.startsWith("/ask") },
];

/** Reads the URL; on dynamic routes it suspends during prerender, so the Sidebar wraps it in Suspense. */
export function ActiveNav() {
  return <NavLinks path={usePathname() ?? "/"} />;
}

/** path=null: prerender fallback (no item highlighted until the URL is known). */
export function NavLinks({ path }: { path: string | null }) {
  return (
    <nav aria-label="main">
      {ITEMS.map((i) => (
        <Link key={i.href} href={i.href} aria-current={path !== null && i.match(path) ? "page" : undefined}>
          {i.label}
        </Link>
      ))}
    </nav>
  );
}
