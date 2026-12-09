"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  FileCode2,
  Layers,
  Loader2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";

interface TourStep {
  badge: string;
  title: string;
  subtitle: string;
  highlights: { label: string; detail: string }[];
  icon: React.ComponentType<{ className?: string }>;
}

const TOUR_STEPS: TourStep[] = [
  {
    badge: "Step 1 of 4 · Open-Source Dual Engines",
    title: "Two Purpose-Built Processing Pipelines",
    subtitle:
      "Letterhead Studio never ruins existing PDFs by naively extracting text—each document format is handled by the right engine.",
    icon: FileCode2,
    highlights: [
      {
        label: "Engine A — PDF Overlay (PyMuPDF)",
        detail:
          "Detects page size & rotation, strips solid white page-fill boxes, places your company letterhead beneath vector content, and preserves signatures, tables, and forms intact.",
      },
      {
        label: "Engine B — Smart Reflow (LibreOffice + python-docx)",
        detail:
          "Strips conflicting headers/footers, enforces letterhead safe margins, repeats table headers across page breaks, keeps signature blocks together, and repeats your letterhead on every page.",
      },
    ],
  },
  {
    badge: "Step 2 of 4 · Template Library & Safe Zones",
    title: "Protect Headers, Footers & Custom Regions",
    subtitle:
      "Upload PDF, PNG, or JPG letterheads once, configure safe printable boxes, and pair different first-page and continuation templates.",
    icon: ShieldCheck,
    highlights: [
      {
        label: "Visual Header & Footer Reserves",
        detail:
          "Define exact top/bottom safe zones in points (pt) plus custom X/Y/Width/Height protected regions around logos, watermarks, and contact bars.",
      },
      {
        label: "First-Page + Continuation Branding",
        detail:
          "Automatically apply a detailed executive cover letterhead on page 1 and a clean continuation sheet on pages 2 and beyond.",
      },
    ],
  },
  {
    badge: "Step 3 of 4 · Visual Studio & Validation",
    title: "Fine-Tune Every Page With Live Previews",
    subtitle:
      "Inspect composed PDFs in-browser via PDF.js with real-time boundary guides, drag alignment, and automated geometric safety checks.",
    icon: SlidersHorizontal,
    highlights: [
      {
        label: "Global or Per-Page Alignment",
        detail:
          "Adjust margins, scale, offset X/Y, background opacity, or swap templates per page without overwriting your document's global defaults.",
      },
      {
        label: "Automated Layout Validation",
        detail:
          "Flags header collisions, edge clipping, blank pages, micro-fonts, and protected-zone overlaps with 1-click recommended adjustments.",
      },
    ],
  },
  {
    badge: "Step 4 of 4 · Instant Open Sandbox",
    title: "Try Sample Documents Right Now",
    subtitle:
      "Load a synthetic sample letterhead along with a 2-page PDF Overlay proposal and multi-page DOCX Smart Reflow agreement to test everything hands-on.",
    icon: Sparkles,
    highlights: [
      {
        label: "Self-Hosted & Open Access",
        detail:
          "Use Letterhead Studio directly in your browser with your private local workspace, saved templates, and safe zones—100% open source.",
      },
      {
        label: "Ready for Production Print & Archive",
        detail:
          "Export clean vector-preserving PDFs with optional page numbering in seconds.",
      },
    ],
  },
];

export function MainTourModal({
  open,
  onClose,
  onDemoCreated,
}: {
  open: boolean;
  onClose: () => void;
  onDemoCreated?: () => void;
}) {
  const router = useRouter();
  const titleId = useId();
  const descId = useId();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const [stepIndex, setStepIndex] = useState(0);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    const prevFocus = document.activeElement as HTMLElement | null;
    const firstBtn = dialogRef.current?.querySelector<HTMLElement>("button");
    firstBtn?.focus();

    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape" && !seeding) {
        onClose();
        return;
      }
      if (e.key === "ArrowRight") {
        setStepIndex((i) => Math.min(TOUR_STEPS.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        setStepIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener("keydown", handleKey);
    return () => {
      window.removeEventListener("keydown", handleKey);
      prevFocus?.focus?.();
    };
  }, [open, seeding, onClose]);

  if (!open) return null;

  const step = TOUR_STEPS[stepIndex];
  const Icon = step.icon;

  async function handleLaunchDemo() {
    setSeeding(true);
    setError(null);
    try {
      const demo = await api.seedDemoWorkspace();
      if (typeof window !== "undefined") {
        window.localStorage.setItem("ls_tour_completed", "1");
      }
      onDemoCreated?.();
      onClose();
      if (demo.jobs.length > 0) {
        router.push(getEditorHref(demo.jobs[0].id));
      } else {
        router.push("/dashboard");
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not initialize sample workspace."
      );
    } finally {
      setSeeding(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[1px]"
      onClick={() => {
        if (!seeding) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
        className="w-full max-w-2xl max-h-[90vh] flex flex-col rounded-2xl border border-borderSubtle bg-surface shadow-sheet overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="shrink-0 flex items-center justify-between border-b border-borderSubtle px-6 py-4 bg-pearl">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cobalt-600 text-white">
              <Icon className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <Badge variant="blue">{step.badge}</Badge>
            </div>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Close product tour"
            disabled={seeding}
            onClick={onClose}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Progress Dots */}
        <div className="shrink-0 flex gap-1.5 px-6 pt-4" aria-label="Tour progress">
          {TOUR_STEPS.map((s, idx) => (
            <button
              key={s.title}
              type="button"
              aria-label={`Go to tour step ${idx + 1}: ${s.title}`}
              aria-current={idx === stepIndex ? "step" : undefined}
              onClick={() => setStepIndex(idx)}
              className={`h-2 flex-1 rounded-full transition-colors ${
                idx === stepIndex
                  ? "bg-cobalt-600"
                  : idx < stepIndex
                  ? "bg-cobalt-200"
                  : "bg-slate-200"
              }`}
            />
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          <div className="space-y-2">
            <h2 id={titleId} className="text-xl font-semibold tracking-tight text-ink">
              {step.title}
            </h2>
            <p id={descId} className="text-sm text-slateMuted leading-relaxed">
              {step.subtitle}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            {step.highlights.map((item) => (
              <div
                key={item.label}
                className="rounded-xl border border-borderSubtle bg-pearl/70 p-4 space-y-1.5"
              >
                <div className="flex items-start gap-2 text-sm font-semibold text-ink">
                  <CheckCircle2 className="h-4 w-4 text-cobalt-600 shrink-0 mt-0.5" />
                  <span>{item.label}</span>
                </div>
                <p className="text-xs text-slateMuted leading-relaxed">
                  {item.detail}
                </p>
              </div>
            ))}
          </div>

          {stepIndex === TOUR_STEPS.length - 1 && (
            <div className="rounded-xl border border-cobalt-100 bg-cobalt-50/70 p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-0.5">
                <div className="text-sm font-semibold text-ink flex items-center gap-1.5">
                  <Layers className="h-4 w-4 text-cobalt-600" />
                  1-Click Sample Workspace
                </div>
                <p className="text-xs text-slateMuted">
                  Generates a clean sample template + ready-to-edit PDF Overlay and DOCX Reflow
                  documents.
                </p>
              </div>
              <Button onClick={handleLaunchDemo} disabled={seeding}>
                {seeding ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Preparing sandbox…
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Load sample & open Editor
                  </>
                )}
              </Button>
            </div>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="shrink-0 mx-6 mb-2 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700"
          >
            {error}
          </div>
        )}

        {/* Footer Controls */}
        <div className="shrink-0 flex flex-wrap items-center justify-between gap-2 border-t border-borderSubtle bg-surface px-6 py-3.5">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              if (typeof window !== "undefined") {
                window.localStorage.setItem("ls_tour_completed", "1");
              }
              onClose();
            }}
            disabled={seeding}
          >
            Close tour
          </Button>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={stepIndex === 0 || seeding}
              onClick={() => setStepIndex((i) => Math.max(0, i - 1))}
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Previous
            </Button>
            {stepIndex < TOUR_STEPS.length - 1 ? (
              <Button
                size="sm"
                onClick={() => setStepIndex((i) => Math.min(TOUR_STEPS.length - 1, i + 1))}
              >
                Next step
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            ) : (
              <Button size="sm" onClick={handleLaunchDemo} disabled={seeding}>
                <Sparkles className="h-3.5 w-3.5" />
                {seeding ? "Loading demo…" : "Try sample workspace"}
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
