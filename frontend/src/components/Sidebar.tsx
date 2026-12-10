import Link from "next/link";
import { Suspense } from "react";

import { ActiveNav, NavLinks } from "./Nav";
import StatusLine from "./StatusLine";

/** Server component. The status line is outside the nav's Suspense boundary and is rendered on the server, so
 *  "last updated" is in the HTML of every page (it no longer waits for a browser request after hydration). */
export default function Sidebar() {
  return (
    <aside className="sidebar">
      <Link href="/" className="brand">
        <span className="brand-mark" aria-hidden>
          RF
        </span>
        RoboForge
      </Link>
      <Suspense fallback={<NavLinks path={null} />}>
        <ActiveNav />
      </Suspense>
      <div className="side-foot">
        <Suspense fallback={null}>
          <StatusLine />
        </Suspense>
        <div>read-only · committed files only</div>
      </div>
    </aside>
  );
}
