import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Tool Defaults",
  description: "Configure default margins, output page sizes, and inspect PDF engine status.",
  robots: { index: false, follow: false },
};

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
