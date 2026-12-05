import type { Metadata } from "next";
import { HomeLanding } from "@/components/home/home-landing";

export const metadata: Metadata = {
  title: "Letterhead Studio — Open-Source Document Composition & Automation",
  description:
    "Open-source enterprise PDF overlay (PyMuPDF) and DOCX/TXT smart document reflow (LibreOffice) platform with safe zones, visual editor, and instant workspace.",
};

export default function HomePage() {
  return <HomeLanding />;
}
