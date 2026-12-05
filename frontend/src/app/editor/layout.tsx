import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Document Editor",
  description: "Interactive PDF.js preview, margin tuning, per-page alignment, and layout validation.",
  robots: { index: false, follow: false },
};

export default function EditorLayout({ children }: { children: React.ReactNode }) {
  return children;
}
