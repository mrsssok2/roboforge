import type { Metadata } from "next";
import Link from "next/link";

import "./globals.css";

export const metadata: Metadata = {
  title: "RoboForge",
  description: "Logs + results hub for the robot projects",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <Link href="/" className="brand">
            RoboForge
          </Link>
          <nav className="small">
            <Link href="/">projects</Link> · <Link href="/incidents">incidents</Link> · <Link href="/whatif">what-if lab</Link>
          </nav>
          <span className="muted small">committed results + incidents of gurdy2-4, humanoid, humanoid2 (read-only)</span>
        </header>
        {children}
      </body>
    </html>
  );
}
