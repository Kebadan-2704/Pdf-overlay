import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Template Library",
  description: "Upload PDF, PNG, and JPG letterheads and calibrate protected safe zones.",
  robots: { index: false, follow: false },
};

export default function TemplatesLayout({ children }: { children: React.ReactNode }) {
  return children;
}
