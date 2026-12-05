import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Terms & Open-Source License",
  description:
    "GNU AGPL-3.0 open-source licensing and self-hosted operational guidelines for Letterhead Studio.",
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
  return (
    <main className="min-h-screen bg-pearl py-12 px-4 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl space-y-6">
        <Link href="/" className={buttonVariants({ variant: "outline", size: "sm" })}>
          <ArrowLeft className="h-4 w-4" />
          Back to Letterhead Studio
        </Link>

        <article className="rounded-2xl border border-borderSubtle bg-surface p-6 sm:p-8 shadow-card space-y-5">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Terms of Use &amp; Open-Source License
          </h1>
          <p className="text-sm text-slateMuted leading-relaxed">
            Letterhead Studio is released as open-source software under the{" "}
            <strong>GNU Affero General Public License v3.0 (AGPL-3.0)</strong> in compatibility
            with its PyMuPDF (`AGPL-3.0`) composition engine.
          </p>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">1. Open-Source Rights &amp; Duties</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              You may run, study, modify, and self-host Letterhead Studio freely. If you distribute
              modified versions or host a modified network service under AGPL-3.0, you must make the
              corresponding source code available under the same license (unless holding an
              applicable commercial Artifex PyMuPDF license).
            </p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">2. Content &amp; Visual Verification</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              Automated layout validation checks help detect clipped edges, header/footer overlap,
              and blank pages, but operators remain responsible for reviewing final composed PDFs
              before printing or official dispatch.
            </p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-base font-semibold text-ink">3. As-Is Warranty Disclaimer</h2>
            <p className="text-sm text-slateMuted leading-relaxed">
              Consistent with GNU AGPL-3.0 Sections 15–16, this software is provided without
              warranty of any kind to the fullest extent permitted by applicable law.
            </p>
          </section>
        </article>
      </div>
    </main>
  );
}
