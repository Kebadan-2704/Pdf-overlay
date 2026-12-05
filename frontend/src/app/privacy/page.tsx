import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Privacy Notice",
  description:
    "Letterhead Studio operates strictly locally as a self-hosted tool with zero sign-in, accounts, or customer data tracking.",
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
  return (
    <main className="min-h-screen bg-pearl py-12 px-4 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl space-y-6">
        <Link href="/" className={buttonVariants({ variant: "outline", size: "sm" })}>
          <ArrowLeft className="h-4 w-4" />
          Back to Letterhead Studio
        </Link>

        <article className="rounded-2xl border border-borderSubtle bg-surface p-6 sm:p-8 shadow-card space-y-5">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Privacy &amp; Local Tool Architecture
          </h1>
          <p className="text-sm text-slateMuted leading-relaxed">
            Letterhead Studio is an open-source document composition utility designed to run directly
            on your workstation or self-hosted container with zero user accounts, sign-in forms, or
            customer tracking.
          </p>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">1. Zero Accounts or Customer Data</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              The tool does not ask for names, emails, passwords, OAuth logins, or billing profiles.
              Only uploaded templates, source documents, layout preferences, and composed PDF outputs
              exist inside your configured local storage directory (`STORAGE_ROOT`).
            </p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">2. 100% Local Processing</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              Engine A (PyMuPDF PDF Overlay) and Engine B (python-docx + LibreOffice Headless Smart
              Reflow) run strictly locally with no external cloud conversion or AI calls.
            </p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">3. File Retention &amp; Deletion</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              Deleting any template or job immediately removes its metadata record and stored binary
              artifacts. Temporary working directories are deleted at the end of every job.
            </p>
          </section>
        </article>
      </div>
    </main>
  );
}
