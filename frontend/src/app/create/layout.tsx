import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Create Document",
  description: "Compose PDF Overlay or Smart Reflow documents onto company letterhead templates.",
  robots: { index: false, follow: false },
};

export default function CreateLayout({ children }: { children: React.ReactNode }) {
  return children;
}
