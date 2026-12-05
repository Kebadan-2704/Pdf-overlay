import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Visual Studio Editor",
  description:
    "Live PDF.js inspection, safe margins calibration, per-page overrides, and layout validation.",
  robots: { index: false, follow: false },
};

export default function JobEditorLayout({ children }: { children: React.ReactNode }) {
  return children;
}
