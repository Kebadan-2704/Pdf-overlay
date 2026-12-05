import type { Metadata, Viewport } from "next";
import "./globals.css";

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || "http://127.0.0.1:3000";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#2563EB",
};

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: "Letterhead Studio — Open-Source Document Composition & Automation",
    template: "%s | Letterhead Studio",
  },
  description:
    "Open-source PDF overlay (PyMuPDF) and smart DOCX/TXT document reflow (LibreOffice) platform with safe zones, visual inspection, and interactive product tour.",
  alternates: {
    canonical: "/",
  },
  openGraph: {
    type: "website",
    siteName: "Letterhead Studio",
    title: "Letterhead Studio — Open-Source Document Composition Platform",
    description:
      "Compose fixed-layout PDFs and reflow editable DOCX/TXT documents cleanly onto reusable company letterheads.",
    url: "/",
  },
  twitter: {
    card: "summary",
    title: "Letterhead Studio — Open-Source Document Composition",
    description:
      "Deterministic PDF overlay and LibreOffice smart document reflow on company letterheads.",
  },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased bg-pearl text-ink">{children}</body>
    </html>
  );
}
