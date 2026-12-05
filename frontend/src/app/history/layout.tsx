import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Processing History",
  description: "Inspect composed outputs, validation findings, reprocess runs, and exports.",
  robots: { index: false, follow: false },
};

export default function HistoryLayout({ children }: { children: React.ReactNode }) {
  return children;
}
