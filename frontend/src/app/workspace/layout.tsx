import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Upload Workspace",
  description: "Stage and batch-process PDF, DOCX, and TXT files over company letterheads.",
  robots: { index: false, follow: false },
};

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return children;
}
