import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Dashboard",
  description: "Open-source studio overview of processed documents, templates, and product tour.",
  robots: { index: false, follow: false },
};

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
