import type { Metadata } from "next";

import { Suspense } from "react";

import Sidebar, { SidebarView } from "@/components/Sidebar";

import "./globals.css";

export const metadata: Metadata = {
  title: "RoboForge",
  description: "Logs + results hub for the robot projects",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <div className="shell">
          <Suspense fallback={<SidebarView path={null} />}>
            <Sidebar />
          </Suspense>
          <div>{children}</div>
        </div>
      </body>
    </html>
  );
}
