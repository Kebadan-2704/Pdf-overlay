"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  Compass,
  FileCode2,
  FolderUp,
  Layers,
  Loader2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { MainTourModal } from "@/components/tour/main-tour-modal";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { cn } from "@/lib/utils";

export function HomeLanding() {
  const router = useRouter();
  const [tourOpen, setTourOpen] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleTrySample() {
    setSeeding(true);
    setError(null);
    try {
      const demo = await api.seedDemoWorkspace();
      if (demo.jobs.length > 0) {
        router.push(getEditorHref(demo.jobs[0].id));
      } else {
        router.push("/dashboard");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load sample workspace.");
    } finally {
      setSeeding(false);
    }
  }

  return (
    <div className="min-h-screen bg-pearl flex flex-col">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-cobalt-600 focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>

      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-borderSubtle bg-surface/95 backdrop-blur-sm">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
          <Link href="/" className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cobalt-600 text-white text-xs font-semibold shadow-sm">
              LS
            </div>
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight text-ink truncate">
                Letterhead Studio
              </div>
              <div className="text-[11px] text-slateMuted truncate hidden sm:block">
                Open-Source Document Tool
              </div>
            </div>
          </Link>

          <nav aria-label="Primary navigation" className="flex items-center gap-2 sm:gap-3">
            <Button
              variant="ghost"
              size="sm"
              aria-label="Start interactive Main Tour"
              onClick={() => setTourOpen(true)}
            >
              <Compass className="h-4 w-4 text-cobalt-600" />
              <span className="hidden sm:inline">Main Tour</span>
            </Button>

            <Link
              href="/templates"
              className={cn(
                buttonVariants({ variant: "outline", size: "sm" }),
                "hidden sm:inline-flex"
              )}
            >
              <Layers className="h-3.5 w-3.5" />
              Templates
            </Link>

            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "default", size: "sm" }))}
            >
              Open Studio
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
        <section className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 pt-10 pb-12 sm:pt-14 sm:pb-16 space-y-10">
          {/* Hero */}
          <div className="max-w-3xl space-y-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="blue">Open Source · GNU AGPL-3.0</Badge>
              <Badge variant="neutral">Self-Hosted Document Utility</Badge>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-semibold tracking-tight text-ink leading-tight">
              Deterministic PDF overlay &amp; smart DOCX reflow on reusable company letterheads.
            </h1>

            <p className="text-base sm:text-lg text-slateMuted leading-relaxed">
              Upload your permanent letterhead template once, configure protected header, footer,
              and watermark zones, then compose print-ready PDFs from either fixed-layout PDFs or
              editable Word and plain-text documents—zero accounts, strictly local processing.
            </p>

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
              >
                {error}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link href="/dashboard" className={buttonVariants({ size: "lg" })}>
                Open Studio Workspace
                <ArrowRight className="h-4 w-4" />
              </Link>

              <Button variant="outline" size="lg" onClick={() => setTourOpen(true)}>
                <Compass className="h-4 w-4 text-cobalt-600" />
                Start Main Tour
              </Button>

              <Button
                variant="secondary"
                size="lg"
                disabled={seeding}
                onClick={() => void handleTrySample()}
              >
                {seeding ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Preparing sandbox…
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4 text-cobalt-600" />
                    Try Sample Documents
                  </>
                )}
              </Button>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-1 text-xs text-slateMuted">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                Instant local tool — zero customer tracking
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                Runs locally with PyMuPDF &amp; LibreOffice
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                Open source under GNU AGPL-3.0
              </span>
            </div>
          </div>

          {/* Dual Engine Breakdown */}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="blue">Engine A</Badge>
                  <span className="text-xs font-mono text-slateMuted">PyMuPDF Vector Pipeline</span>
                </div>
                <CardTitle as="h2" className="pt-2 flex items-center gap-2 text-lg">
                  <Layers className="h-5 w-5 text-cobalt-600 shrink-0" />
                  PDF Overlay (Fixed Layout Preservation)
                </CardTitle>
                <CardDescription>
                  Built for pre-formatted invoices, remittances, forms, and signed statements.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-sm text-slateMuted">
                <p>
                  Never flattens or extracts-and-redraws fixed PDFs. Automatically detects
                  dimensions &amp; rotation, strips opaque full-page white backgrounds, and layers
                  your letterhead cleanly underneath original vectors and tables.
                </p>
                <div className="pt-1">
                  <Link
                    href="/create"
                    className="inline-flex items-center gap-1 text-xs font-medium text-cobalt-600 hover:underline"
                  >
                    Compose a PDF Overlay <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="blue">Engine B</Badge>
                  <span className="text-xs font-mono text-slateMuted">
                    python-docx + LibreOffice
                  </span>
                </div>
                <CardTitle as="h2" className="pt-2 flex items-center gap-2 text-lg">
                  <FileCode2 className="h-5 w-5 text-cobalt-600 shrink-0" />
                  Smart Document Reflow (DOCX &amp; TXT)
                </CardTitle>
                <CardDescription>
                  Built for editable letters, contracts, reports, and multi-page proposals.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-sm text-slateMuted">
                <p>
                  Strips legacy Word headers/footers, enforces template safe margins, keeps
                  signature blocks together, repeats table header rows across page breaks, and
                  repeats your letterhead across every generated page.
                </p>
                <div className="pt-1">
                  <Link
                    href="/workspace"
                    className="inline-flex items-center gap-1 text-xs font-medium text-cobalt-600 hover:underline"
                  >
                    Open batch Upload Workspace <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* 3-Step Workflow Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-borderSubtle bg-surface p-5 space-y-2 shadow-card">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cobalt-50 text-cobalt-600 border border-cobalt-100">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <h2 className="text-sm font-semibold text-ink">1. Define Safe Zones</h2>
              <p className="text-xs text-slateMuted leading-relaxed">
                Upload PDF/PNG/JPG templates, calibrate header/footer reserves, and assign custom
                protected boxes so text never collides with logos or footers.
              </p>
            </div>

            <div className="rounded-xl border border-borderSubtle bg-surface p-5 space-y-2 shadow-card">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cobalt-50 text-cobalt-600 border border-cobalt-100">
                <FolderUp className="h-4 w-4" />
              </div>
              <h2 className="text-sm font-semibold text-ink">2. Auto-Route &amp; Compose</h2>
              <p className="text-xs text-slateMuted leading-relaxed">
                Drop single or batch PDF, DOCX, and TXT files. Supports distinct first-page and
                continuation-page letterheads plus optional page numbering.
              </p>
            </div>

            <div className="rounded-xl border border-borderSubtle bg-surface p-5 space-y-2 shadow-card">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cobalt-50 text-cobalt-600 border border-cobalt-100">
                <SlidersHorizontal className="h-4 w-4" />
              </div>
              <h2 className="text-sm font-semibold text-ink">3. Inspect &amp; Export</h2>
              <p className="text-xs text-slateMuted leading-relaxed">
                Fine-tune global or per-page offsets, margins, and scale in the PDF.js visual
                workbench with real-time collision checks before downloading.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-borderSubtle bg-surface">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between text-xs text-slateMuted">
          <div>
            <strong>Letterhead Studio</strong> · Open-Source Document Composition Tool · Licensed
            under GNU AGPL-3.0
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <button
              type="button"
              onClick={() => setTourOpen(true)}
              className="hover:text-ink hover:underline"
            >
              Main Tour
            </button>
            <Link href="/templates" className="hover:text-ink hover:underline">
              Templates
            </Link>
            <Link href="/workspace" className="hover:text-ink hover:underline">
              Workspace
            </Link>
            <Link href="/privacy" className="hover:text-ink hover:underline">
              Privacy
            </Link>
            <Link href="/terms" className="hover:text-ink hover:underline">
              Terms
            </Link>
          </div>
        </div>
      </footer>

      <MainTourModal open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
