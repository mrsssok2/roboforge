import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RoboForge",
  description: "Logs + results hub for the robot projects",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
