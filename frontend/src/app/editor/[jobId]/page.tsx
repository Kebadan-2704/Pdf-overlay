"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  Loader2,
  Maximize2,
  Move,
  Redo2,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  Sparkles,
  Undo2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import {
  PdfStageCanvas,
  PdfThumbnailItem,
  usePdfDocument,
} from "@/components/preview/pdf-viewer";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { api, ApiError, resolveBackendUrl } from "@/lib/api";
import { cn, formatIssueCode, round1 } from "@/lib/utils";
import type {
  LayoutSuggestion,
  LetterheadTemplate,
  OrientationChoice,
  PageSizeChoice,
  PlacementModeChoice,
  ProcessingJob,
  ProcessingSettings,
} from "@/types/api";

type EditableSettings = Omit<ProcessingSettings, "id" | "job_id" | "updated_at">;

const PER_PAGE_KEYS = new Set([
  "offset_x",
  "offset_y",
  "content_scale",
  "margin_top",
  "margin_bottom",
  "margin_left",
  "margin_right",
]);

const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

function extractEditable(s: ProcessingSettings): EditableSettings {
  return {
    first_template_id: s.first_template_id,
    continuation_template_id: s.continuation_template_id,
    use_continuation_template: s.use_continuation_template,
    page_size: s.page_size,
    custom_width: s.custom_width,
    custom_height: s.custom_height,
    orientation: s.orientation,
    placement_mode: s.placement_mode,
    offset_x: round1(s.offset_x),
    offset_y: round1(s.offset_y),
    content_scale: s.content_scale,
    margin_top: round1(s.margin_top),
    margin_bottom: round1(s.margin_bottom),
    margin_left: round1(s.margin_left),
    margin_right: round1(s.margin_right),
    background_opacity: s.background_opacity,
    preserve_aspect_ratio: s.preserve_aspect_ratio,
    page_numbering_enabled: s.page_numbering_enabled,
    page_numbering_format: s.page_numbering_format,
    page_overrides_json: s.page_overrides_json ?? {},
  };
}

export default function DocumentEditorPage() {
  const params = useParams<{ jobId: string }>();
  const jobId = params.jobId;

  const [job, setJob] = useState<ProcessingJob | null>(null);
  const [templates, setTemplates] = useState<LetterheadTemplate[]>([]);
  const [suggestions, setSuggestions] = useState<LayoutSuggestion[]>([]);
  const [draft, setDraft] = useState<EditableSettings | null>(null);
  const [undoStack, setUndoStack] = useState<EditableSettings[]>([]);
  const [redoStack, setRedoStack] = useState<EditableSettings[]>([]);

  const [currentPage, setCurrentPage] = useState(1);
  const [zoomMode, setZoomMode] = useState<"fit" | "manual">("fit");
  const [zoom, setZoom] = useState(() =>
    typeof window !== "undefined" && window.innerWidth < 640 ? 0.46 : 0.88
  );
  const [pageWidthPt, setPageWidthPt] = useState(595.28);

  const [showGuides, setShowGuides] = useState(true);
  const [dragEnabled, setDragEnabled] = useState(true);
  const [perPageMode, setPerPageMode] = useState(false);
  const [rightTab, setRightTab] = useState<"settings" | "validation">("settings");
  const [mobilePanel, setMobilePanel] = useState<"canvas" | "pages" | "settings">("canvas");

  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewBust, setPreviewBust] = useState(0);

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const requestSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const stageContainerRef = useRef<HTMLDivElement | null>(null);

  // Disable canvas drag by default on coarse-pointer (touch) devices so vertical scrolling works freely
  useEffect(() => {
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(pointer: coarse)").matches
    ) {
      setDragEnabled(false);
    }
  }, []);

  // Dynamically recompute Fit-Width zoom on viewport/container resize (runs once stage mounts too)
  useEffect(() => {
    if (zoomMode !== "fit" || loading || !draft) return;
    const container = stageContainerRef.current;
    if (!container || typeof ResizeObserver === "undefined") return;

    function recompute(width: number) {
      if (width <= 0) return;
      const horizontalPadding = width < 480 ? 24 : 48;
      const available = Math.max(200, width - horizontalPadding);
      const nextZoom = Number(
        Math.min(1.2, Math.max(0.32, available / Math.max(pageWidthPt, 100))).toFixed(2)
      );
      setZoom(nextZoom);
    }

    recompute(container.clientWidth);
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        recompute(entry.contentRect.width);
      }
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, [zoomMode, pageWidthPt, mobilePanel, loading, draft]);

  const loadSuggestions = useCallback(async (id: string) => {
    try {
      const res = await api.getJobSuggestions(id);
      setSuggestions(res.suggestions);
    } catch {
      setSuggestions([]);
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([api.getJob(jobId), api.listTemplates()])
      .then(([j, tpls]) => {
        setJob(j);
        setTemplates(tpls);
        if (j.settings) {
          setDraft(extractEditable(j.settings));
        }
        setDirty(false);
        void loadSuggestions(j.id);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load editor."))
      .finally(() => setLoading(false));
  }, [jobId, loadSuggestions]);

  // Poll job while in non-terminal background Celery queue states
  useEffect(() => {
    if (!job || TERMINAL_STATUSES.has(job.status)) return;
    let active = true;
    const timer = setInterval(() => {
      void api
        .getJob(job.id)
        .then((updated) => {
          if (!active) return;
          setJob(updated);
          if (updated.settings && !dirty) {
            setDraft(extractEditable(updated.settings));
          }
          if (TERMINAL_STATUSES.has(updated.status)) {
            setPreviewBust((v) => v + 1);
            void loadSuggestions(updated.id);
          }
        })
        .catch(() => {});
    }, 1200);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [job, dirty, loadSuggestions]);

  // Warn user if navigating away while changes are unsaved or saving
  useEffect(() => {
    if (!dirty && !processing) return;
    function handleBeforeUnload(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [dirty, processing]);

  const commitSettingsToServer = useCallback(
    async (nextSettings: EditableSettings, shouldReprocess = true) => {
      const seq = ++requestSeqRef.current;
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      setProcessing(true);
      setError(null);
      try {
        const updated = await api.updateJobSettings(
          jobId,
          nextSettings,
          shouldReprocess,
          controller.signal
        );
        if (seq !== requestSeqRef.current) return;
        setJob(updated);
        setDirty(false);
        setPreviewBust((v) => v + 1);
        void loadSuggestions(updated.id);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (seq === requestSeqRef.current) {
          setError(err instanceof ApiError ? err.message : "Failed to regenerate preview.");
        }
      } finally {
        if (seq === requestSeqRef.current) {
          setProcessing(false);
        }
      }
    },
    [jobId, loadSuggestions]
  );

  const scheduleDebouncedUpdate = useCallback(
    (nextSettings: EditableSettings) => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        void commitSettingsToServer(nextSettings, true);
      }, 650);
    },
    [commitSettingsToServer]
  );

  useEffect(() => {
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, []);

  function updateDraft(
    patch: Partial<EditableSettings>,
    opts: { immediate?: boolean; forceGlobal?: boolean; pageTemplateOverride?: string | null } = {}
  ) {
    if (!draft) return;
    setUndoStack((prev) => [...prev.slice(-24), draft]);
    setRedoStack([]);
    setDirty(true);

    let next: EditableSettings = { ...draft };

    if (perPageMode && !opts.forceGlobal) {
      const pageKey = String(currentPage);
      const pagePatch: Record<string, unknown> = {
        ...(draft.page_overrides_json[pageKey] ?? {}),
      };
      let wrotePageOverride = false;

      for (const [k, val] of Object.entries(patch)) {
        if (PER_PAGE_KEYS.has(k)) {
          pagePatch[k] = val;
          wrotePageOverride = true;
        } else {
          // Global parameters (page_size, orientation, opacity, templates, numbering) always apply cleanly!
          (next as Record<string, unknown>)[k] = val;
        }
      }

      if (opts.pageTemplateOverride !== undefined) {
        if (opts.pageTemplateOverride) {
          pagePatch.template_id = opts.pageTemplateOverride;
        } else {
          delete pagePatch.template_id;
        }
        wrotePageOverride = true;
      }

      if (wrotePageOverride) {
        next = {
          ...next,
          page_overrides_json: {
            ...draft.page_overrides_json,
            [pageKey]: pagePatch,
          },
        };
      }
    } else {
      next = { ...next, ...patch };
    }

    setDraft(next);
    if (opts.immediate) {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      void commitSettingsToServer(next, true);
    } else {
      scheduleDebouncedUpdate(next);
    }
  }

  function resetCurrentPageOverrides() {
    if (!draft) return;
    const pageKey = String(currentPage);
    if (!(pageKey in draft.page_overrides_json)) return;
    setUndoStack((prev) => [...prev.slice(-24), draft]);
    setRedoStack([]);
    setDirty(true);
    const updatedMap = { ...draft.page_overrides_json };
    delete updatedMap[pageKey];
    const next = { ...draft, page_overrides_json: updatedMap };
    setDraft(next);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    void commitSettingsToServer(next, true);
  }

  function handleUndo() {
    if (!draft || undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((r) => [...r, draft]);
    setDraft(prev);
    setDirty(true);
    scheduleDebouncedUpdate(prev);
  }

  function handleRedo() {
    if (!draft || redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((u) => [...u, draft]);
    setDraft(next);
    setDirty(true);
    scheduleDebouncedUpdate(next);
  }

  async function handleManualProcess() {
    if (!draft) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    await commitSettingsToServer(draft, true);
  }

  async function handleSaveOnly() {
    if (!draft) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    await commitSettingsToServer(draft, false);
  }

  const previewUrl = useMemo(() => {
    const base = resolveBackendUrl(job?.preview_url);
    return base ? `${base}?v=${previewBust}` : null;
  }, [job?.preview_url, previewBust]);

  const { doc: pdfDoc, numPages, loading: pdfLoading, error: pdfError } =
    usePdfDocument(previewUrl);

  useEffect(() => {
    if (numPages > 0 && currentPage > numPages) {
      setCurrentPage(numPages);
    }
  }, [numPages, currentPage]);

  const currentOverride = useMemo(
    () => (draft ? draft.page_overrides_json[String(currentPage)] : undefined),
    [draft, currentPage]
  );

  const activeMargins = useMemo(() => {
    if (!draft) return { top: 116, bottom: 112, left: 42, right: 42 };
    const ov = perPageMode ? currentOverride : undefined;
    return {
      top: round1(ov?.margin_top ?? draft.margin_top),
      bottom: round1(ov?.margin_bottom ?? draft.margin_bottom),
      left: round1(ov?.margin_left ?? draft.margin_left),
      right: round1(ov?.margin_right ?? draft.margin_right),
    };
  }, [draft, perPageMode, currentOverride]);

  const activeOffsets = useMemo(() => {
    if (!draft) return { x: 0, y: 0, scale: 1 };
    const ov = perPageMode ? currentOverride : undefined;
    return {
      x: round1(ov?.offset_x ?? draft.offset_x),
      y: round1(ov?.offset_y ?? draft.offset_y),
      scale: ov?.content_scale ?? draft.content_scale,
    };
  }, [draft, perPageMode, currentOverride]);

  const issues = useMemo(
    () => job?.validation_report?.issues_json ?? [],
    [job?.validation_report?.issues_json]
  );
  const pageSeverityMap = useMemo(() => {
    const map: Record<number, "error" | "warning"> = {};
    for (const iss of issues) {
      if (!iss.page_number) continue;
      if (iss.severity === "error") map[iss.page_number] = "error";
      else if (iss.severity === "warning" && map[iss.page_number] !== "error") {
        map[iss.page_number] = "warning";
      }
    }
    return map;
  }, [issues]);

  const downloadUrl = resolveBackendUrl(job?.download_url);
  const sourceUrl = resolveBackendUrl(job?.source_download_url);
  const isPdfOverlay = job?.processing_mode === "pdf_overlay";

  if (loading || !job || !draft) {
    return (
      <AppShell fullBleed>
        <div className="flex-1 flex items-center justify-center p-12 text-sm text-slateMuted">
          {error ? error : "Loading Document Editor…"}
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell fullBleed>
      {/* Top Editor Toolbar */}
      <div className="border-b border-borderSubtle bg-surface px-3 sm:px-4 py-2 flex flex-wrap items-center justify-between gap-2 sticky top-0 z-20">
        <div className="flex items-center gap-2 min-w-0">
          <Link
            href="/history"
            aria-label="Back to processing history"
            className={buttonVariants({ size: "icon", variant: "ghost" })}
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div className="min-w-0 flex items-center gap-2 flex-wrap">
            <h1 className="text-sm font-semibold text-ink truncate max-w-[160px] sm:max-w-xs">
              {job.document?.original_filename ?? "Document"}
            </h1>
            <Badge variant="blue" className="whitespace-nowrap">
              {isPdfOverlay ? "PDF Overlay" : "Smart Reflow"}
            </Badge>
            <Badge
              variant={processing ? "neutral" : dirty ? "warning" : "success"}
              className="whitespace-nowrap"
            >
              {processing ? (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" />
                  Saving…
                </>
              ) : dirty ? (
                "Unsaved"
              ) : (
                "Saved"
              )}
            </Badge>
          </div>
        </div>

        <div className="flex items-center gap-1 sm:gap-1.5 flex-wrap">
          <Button
            size="sm"
            variant="ghost"
            onClick={handleUndo}
            disabled={undoStack.length === 0}
            aria-label="Undo change"
          >
            <Undo2 className="h-4 w-4" />
            <span className="hidden xl:inline">Undo</span>
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={handleRedo}
            disabled={redoStack.length === 0}
            aria-label="Redo change"
          >
            <Redo2 className="h-4 w-4" />
            <span className="hidden xl:inline">Redo</span>
          </Button>
          <Button
            size="sm"
            variant="outline"
            aria-label="Save settings"
            onClick={() => void handleSaveOnly()}
            disabled={processing}
          >
            <Save className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Save</span>
          </Button>
          <Button
            size="sm"
            variant="secondary"
            aria-label="Process composition"
            onClick={() => void handleManualProcess()}
            disabled={processing}
          >
            <RefreshCw className={cn("h-3.5 w-3.5", processing && "animate-spin")} />
            <span className="hidden sm:inline">Process</span>
          </Button>
          {sourceUrl && (
            <a
              href={sourceUrl}
              target="_blank"
              rel="noreferrer"
              className={cn(
                buttonVariants({ size: "sm", variant: "ghost" }),
                "hidden md:inline-flex"
              )}
            >
              Source
            </a>
          )}
          {downloadUrl && job.status === "COMPLETED" && (
            <a
              href={downloadUrl}
              target="_blank"
              rel="noreferrer"
              className={buttonVariants({ size: "sm" })}
            >
              <Download className="h-3.5 w-3.5" />
              Export PDF
            </a>
          )}
        </div>
      </div>

      {/* Tablet & Mobile Panel Switcher (active < 1280px so 1024px laptops never crush the canvas!) */}
      <div
        role="tablist"
        aria-label="Editor workspace views"
        className="xl:hidden flex border-b border-borderSubtle bg-surface px-3 py-1.5 gap-1 shrink-0"
      >
        {(["canvas", "pages", "settings"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={mobilePanel === tab}
            onClick={() => setMobilePanel(tab)}
            className={cn(
              "flex-1 rounded-md py-1.5 px-2 text-xs font-medium whitespace-nowrap truncate",
              mobilePanel === tab ? "bg-cobalt-50 text-cobalt-700" : "text-slateMuted"
            )}
          >
            {tab === "canvas"
              ? "Preview"
              : tab === "pages"
              ? `Pages (${numPages || job.page_count})`
              : "Settings"}
          </button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="mx-4 mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 shrink-0"
        >
          {error}
        </div>
      )}

      {/* 3-Column Studio Body */}
      <div className="flex-1 min-h-0 flex flex-col xl:flex-row overflow-hidden">
        {/* Left Sidebar: Page Thumbnails */}
        <aside
          aria-label="Document pages"
          className={cn(
            "xl:w-44 shrink-0 border-r border-borderSubtle bg-surface overflow-y-auto p-3 space-y-2.5",
            mobilePanel === "pages" ? "block flex-1" : "hidden xl:block"
          )}
        >
          <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted px-1">
            Pages ({numPages || job.page_count})
          </div>
          {pdfDoc ? (
            Array.from({ length: numPages }, (_, i) => i + 1).map((pg) => (
              <PdfThumbnailItem
                key={pg}
                pdfDoc={pdfDoc}
                pageNumber={pg}
                selected={pg === currentPage}
                issueSeverity={pageSeverityMap[pg] ?? null}
                hasOverride={Boolean(draft.page_overrides_json[String(pg)])}
                onSelect={() => {
                  setCurrentPage(pg);
                  setMobilePanel("canvas");
                }}
              />
            ))
          ) : (
            <div className="text-xs text-slateMuted p-2">Rendering thumbnails…</div>
          )}
        </aside>

        {/* Center: Live PDF Preview Canvas */}
        <section
          aria-label="Document preview stage"
          className={cn(
            "flex-1 min-w-0 bg-pearl flex flex-col overflow-hidden",
            mobilePanel === "canvas" ? "flex" : "hidden xl:flex"
          )}
        >
          {/* Canvas Sub-Toolbar (responsive, zero overflow/clipping at 320px+) */}
          <div className="border-b border-borderSubtle bg-surface/90 px-2.5 sm:px-4 py-1.5 flex flex-wrap items-center justify-between gap-1.5 text-xs shrink-0">
            <div className="flex items-center gap-1">
              <Button
                size="icon"
                variant="ghost"
                aria-label="Previous page"
                disabled={currentPage <= 1}
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <span className="font-mono text-ink px-1 whitespace-nowrap">
                {currentPage} / {numPages || job.page_count || 1}
              </span>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Next page"
                disabled={currentPage >= (numPages || 1)}
                onClick={() => setCurrentPage((p) => Math.min(numPages || 1, p + 1))}
              >
                <ChevronRight className="h-4 w-4" />
              </Button>
            </div>

            <div className="flex items-center gap-1 flex-wrap">
              <Button
                size="sm"
                variant={showGuides ? "secondary" : "ghost"}
                aria-pressed={showGuides}
                aria-label="Toggle safe guides"
                onClick={() => setShowGuides((v) => !v)}
              >
                <Eye className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Guides</span>
              </Button>
              {isPdfOverlay && (
                <Button
                  size="sm"
                  variant={dragEnabled ? "secondary" : "ghost"}
                  aria-pressed={dragEnabled}
                  aria-label="Toggle drag to reposition offset"
                  onClick={() => setDragEnabled((v) => !v)}
                >
                  <Move className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Drag</span>
                </Button>
              )}
              <Button
                size="icon"
                variant="ghost"
                aria-label="Zoom out"
                onClick={() => {
                  setZoomMode("manual");
                  setZoom((z) => Math.max(0.3, Number((z - 0.1).toFixed(2))));
                }}
              >
                <ZoomOut className="h-4 w-4" />
              </Button>
              <span className="font-mono w-10 text-center tabular-nums">
                {Math.round(zoom * 100)}%
              </span>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Zoom in"
                onClick={() => {
                  setZoomMode("manual");
                  setZoom((z) => Math.min(1.8, Number((z + 0.1).toFixed(2))));
                }}
              >
                <ZoomIn className="h-4 w-4" />
              </Button>
              <Button
                size="icon"
                variant={zoomMode === "fit" ? "secondary" : "ghost"}
                aria-label="Fit preview to width"
                onClick={() => setZoomMode("fit")}
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          <div
            ref={stageContainerRef}
            className="relative flex-1 overflow-auto p-3 sm:p-6 flex items-start justify-center"
          >
            {(processing || !TERMINAL_STATUSES.has(job.status)) && (
              <div className="fixed bottom-4 right-4 sm:static sm:hidden md:flex md:absolute md:top-4 md:right-4 md:bottom-auto z-20 flex items-center gap-2 rounded-full border border-borderSubtle bg-surface px-3 py-1.5 text-xs font-medium text-ink shadow-card">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-cobalt-600" />
                Updating composition…
              </div>
            )}

            {job.status === "FAILED" ? (
              <div className="max-w-md rounded-xl border border-red-200 bg-surface p-6 text-center space-y-2 shadow-card">
                <ShieldAlert className="mx-auto h-8 w-8 text-red-600" />
                <div className="text-sm font-semibold text-ink">Processing failed</div>
                <p className="text-xs text-red-700">{job.error_message || "Unknown error"}</p>
              </div>
            ) : !TERMINAL_STATUSES.has(job.status) && !pdfDoc ? (
              <div className="py-16 flex flex-col items-center gap-2 text-sm text-slateMuted">
                <Loader2 className="h-6 w-6 animate-spin text-cobalt-600" />
                <span>Composing document pages ({job.status})…</span>
              </div>
            ) : pdfLoading && !pdfDoc ? (
              <div className="py-16 text-sm text-slateMuted">Loading preview canvas…</div>
            ) : pdfError ? (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700"
              >
                {pdfError}
              </div>
            ) : pdfDoc ? (
              <PdfStageCanvas
                pdfDoc={pdfDoc}
                pageNumber={currentPage}
                zoom={zoom}
                showGuides={showGuides}
                margins={activeMargins}
                issues={issues}
                interactiveDrag={dragEnabled && isPdfOverlay}
                onPageSizeDetected={(w) => setPageWidthPt(w)}
                onDragDelta={(dx, dy) =>
                  updateDraft(
                    {
                      offset_x: round1(activeOffsets.x + dx),
                      offset_y: round1(activeOffsets.y + dy),
                    },
                    { immediate: true }
                  )
                }
              />
            ) : null}
          </div>
        </section>

        {/* Right Sidebar: Settings & Validation */}
        <aside
          aria-label="Layout settings and validation"
          className={cn(
            "xl:w-80 2xl:w-[340px] shrink-0 border-l border-borderSubtle bg-surface flex flex-col overflow-hidden",
            mobilePanel === "settings" ? "flex flex-1" : "hidden xl:flex"
          )}
        >
          <div
            role="tablist"
            aria-label="Inspector panels"
            className="flex border-b border-borderSubtle p-2 gap-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === "settings"}
              onClick={() => setRightTab("settings")}
              className={cn(
                "flex-1 rounded-lg py-1.5 text-xs font-medium transition-colors",
                rightTab === "settings"
                  ? "bg-cobalt-50 text-cobalt-700"
                  : "text-slateMuted hover:text-ink"
              )}
            >
              Layout settings
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={rightTab === "validation"}
              onClick={() => setRightTab("validation")}
              className={cn(
                "flex-1 rounded-lg py-1.5 text-xs font-medium transition-colors flex items-center justify-center gap-1.5",
                rightTab === "validation"
                  ? "bg-cobalt-50 text-cobalt-700"
                  : "text-slateMuted hover:text-ink"
              )}
            >
              Validation
              {job.validation_report && (
                <span
                  className={cn(
                    "rounded-full px-1.5 py-0.5 text-[10px] font-semibold",
                    job.validation_report.error_count > 0
                      ? "bg-red-100 text-red-700"
                      : job.validation_report.warning_count > 0
                      ? "bg-amber-100 text-amber-800"
                      : "bg-emerald-100 text-emerald-700"
                  )}
                >
                  {job.validation_report.error_count + job.validation_report.warning_count}
                </span>
              )}
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-5">
            {rightTab === "settings" ? (
              <>
                {/* Per-page scope toggle */}
                <div className="rounded-lg border border-borderSubtle bg-pearl p-3 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <Label htmlFor="ed-per-page-toggle" className="cursor-pointer space-y-0.5">
                      <span className="block text-xs font-medium text-ink">
                        Page-specific alignment
                      </span>
                      <span className="block text-[11px] font-normal text-slateMuted">
                        {perPageMode
                          ? `Scoping offsets, scale & margins to Page ${currentPage}`
                          : "Applies to all pages globally"}
                      </span>
                    </Label>
                    <input
                      id="ed-per-page-toggle"
                      type="checkbox"
                      checked={perPageMode}
                      onChange={(e) => setPerPageMode(e.target.checked)}
                      className="rounded border-borderSubtle text-cobalt-600 focus:ring-cobalt-600"
                    />
                  </div>

                  {perPageMode && (
                    <div className="space-y-2 border-t border-borderSubtle pt-2">
                      <div className="space-y-1">
                        <Label htmlFor="ed-page-tpl-override">
                          Page {currentPage} template override
                        </Label>
                        <Select
                          id="ed-page-tpl-override"
                          value={currentOverride?.template_id ?? ""}
                          onChange={(e) =>
                            updateDraft(
                              {},
                              {
                                immediate: true,
                                pageTemplateOverride: e.target.value || null,
                              }
                            )
                          }
                        >
                          <option value="">Use default (first / continuation)</option>
                          {templates.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.name} ({t.page_size_name})
                            </option>
                          ))}
                        </Select>
                      </div>
                      {currentOverride && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="w-full"
                          onClick={resetCurrentPageOverrides}
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Reset Page {currentPage} overrides
                        </Button>
                      )}
                    </div>
                  )}
                </div>

                {/* Global Templates */}
                <div className="space-y-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                    Letterhead templates (global)
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="ed-first-tpl">First-page template</Label>
                    <Select
                      id="ed-first-tpl"
                      name="first_template_id"
                      value={draft.first_template_id ?? ""}
                      onChange={(e) =>
                        updateDraft(
                          { first_template_id: e.target.value },
                          { immediate: true, forceGlobal: true }
                        )
                      }
                    >
                      {templates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.page_size_name})
                        </option>
                      ))}
                    </Select>
                  </div>

                  <label
                    htmlFor="ed-use-cont"
                    className="flex items-center gap-2 text-xs text-ink cursor-pointer"
                  >
                    <input
                      id="ed-use-cont"
                      name="use_continuation_template"
                      type="checkbox"
                      checked={draft.use_continuation_template}
                      onChange={(e) =>
                        updateDraft(
                          { use_continuation_template: e.target.checked },
                          { immediate: true, forceGlobal: true }
                        )
                      }
                      className="rounded border-borderSubtle text-cobalt-600"
                    />
                    Separate continuation-page template
                  </label>

                  {draft.use_continuation_template && (
                    <div className="space-y-1.5">
                      <Label htmlFor="ed-cont-tpl">Continuation template (pages 2+)</Label>
                      <Select
                        id="ed-cont-tpl"
                        name="continuation_template_id"
                        value={draft.continuation_template_id ?? ""}
                        onChange={(e) =>
                          updateDraft(
                            { continuation_template_id: e.target.value || null },
                            { immediate: true, forceGlobal: true }
                          )
                        }
                      >
                        <option value="">Same as first page</option>
                        {templates.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                  )}
                </div>

                {/* Positioning & Scaling (Engine A full control, Engine B informative) */}
                {isPdfOverlay ? (
                  <div className="border-t border-borderSubtle pt-4 space-y-3">
                    <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                      Positioning &amp; scaling
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="ed-placement">Placement mode</Label>
                      <Select
                        id="ed-placement"
                        name="placement_mode"
                        value={draft.placement_mode}
                        onChange={(e) =>
                          updateDraft(
                            { placement_mode: e.target.value as PlacementModeChoice },
                            { immediate: true, forceGlobal: true }
                          )
                        }
                      >
                        <option value="fit_safe_area">Fit safely inside margins</option>
                        <option value="contain_page">Contain full page</option>
                        <option value="custom">Custom offset &amp; scale</option>
                      </Select>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5">
                      <div className="space-y-1">
                        <Label htmlFor="ed-offset-x">Horizontal offset (pt)</Label>
                        <Input
                          id="ed-offset-x"
                          name="offset_x"
                          type="number"
                          step="any"
                          className="font-mono"
                          value={activeOffsets.x}
                          onChange={(e) =>
                            updateDraft({ offset_x: round1(Number(e.target.value)) })
                          }
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="ed-offset-y">Vertical offset (pt)</Label>
                        <Input
                          id="ed-offset-y"
                          name="offset_y"
                          type="number"
                          step="any"
                          className="font-mono"
                          value={activeOffsets.y}
                          onChange={(e) =>
                            updateDraft({ offset_y: round1(Number(e.target.value)) })
                          }
                        />
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex justify-between text-xs">
                        <Label htmlFor="ed-scale">Content scale</Label>
                        <span className="font-mono text-ink">
                          {(activeOffsets.scale * 100).toFixed(0)}%
                        </span>
                      </div>
                      <input
                        id="ed-scale"
                        name="content_scale"
                        type="range"
                        min="0.25"
                        max="2.5"
                        step="0.01"
                        value={activeOffsets.scale}
                        onChange={(e) => updateDraft({ content_scale: Number(e.target.value) })}
                        className="w-full accent-cobalt-600"
                      />
                    </div>

                    <label
                      htmlFor="ed-aspect"
                      className="flex items-center gap-2 text-xs text-ink cursor-pointer"
                    >
                      <input
                        id="ed-aspect"
                        name="preserve_aspect_ratio"
                        type="checkbox"
                        checked={draft.preserve_aspect_ratio}
                        onChange={(e) =>
                          updateDraft(
                            { preserve_aspect_ratio: e.target.checked },
                            { immediate: true, forceGlobal: true }
                          )
                        }
                        className="rounded border-borderSubtle text-cobalt-600"
                      />
                      Preserve content aspect ratio
                    </label>
                  </div>
                ) : (
                  <div className="border-t border-borderSubtle pt-4">
                    <div className="rounded-lg border border-borderSubtle bg-pearl p-3 text-xs text-slateMuted">
                      <strong className="text-ink block mb-0.5">Smart Reflow layout</strong>
                      DOCX/TXT content flows dynamically within your safe margins below across all
                      automatically generated pages.
                    </div>
                  </div>
                )}

                {/* Margins */}
                <div className="border-t border-borderSubtle pt-4 space-y-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                    Safe margins (pt)
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="space-y-1">
                      <Label htmlFor="ed-margin-top">Top margin</Label>
                      <Input
                        id="ed-margin-top"
                        name="margin_top"
                        type="number"
                        step="any"
                        min={0}
                        className="font-mono"
                        value={activeMargins.top}
                        onChange={(e) =>
                          updateDraft({ margin_top: round1(Number(e.target.value)) })
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="ed-margin-bottom">Bottom margin</Label>
                      <Input
                        id="ed-margin-bottom"
                        name="margin_bottom"
                        type="number"
                        step="any"
                        min={0}
                        className="font-mono"
                        value={activeMargins.bottom}
                        onChange={(e) =>
                          updateDraft({ margin_bottom: round1(Number(e.target.value)) })
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="ed-margin-left">Left margin</Label>
                      <Input
                        id="ed-margin-left"
                        name="margin_left"
                        type="number"
                        step="any"
                        min={0}
                        className="font-mono"
                        value={activeMargins.left}
                        onChange={(e) =>
                          updateDraft({ margin_left: round1(Number(e.target.value)) })
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="ed-margin-right">Right margin</Label>
                      <Input
                        id="ed-margin-right"
                        name="margin_right"
                        type="number"
                        step="any"
                        min={0}
                        className="font-mono"
                        value={activeMargins.right}
                        onChange={(e) =>
                          updateDraft({ margin_right: round1(Number(e.target.value)) })
                        }
                      />
                    </div>
                  </div>
                </div>

                {/* Page Size, Orientation & Background */}
                <div className="border-t border-borderSubtle pt-4 space-y-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                    Page &amp; background (global)
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="space-y-1">
                      <Label htmlFor="ed-page-size">Page size</Label>
                      <Select
                        id="ed-page-size"
                        name="page_size"
                        value={draft.page_size}
                        onChange={(e) =>
                          updateDraft(
                            { page_size: e.target.value as PageSizeChoice },
                            { immediate: true, forceGlobal: true }
                          )
                        }
                      >
                        <option value="match_template">Match template</option>
                        <option value="keep_content">Keep content</option>
                        <option value="A4">A4</option>
                        <option value="A3">A3</option>
                        <option value="A5">A5</option>
                        <option value="Letter">Letter</option>
                        <option value="Legal">Legal</option>
                        <option value="custom">Custom</option>
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="ed-orientation">Orientation</Label>
                      <Select
                        id="ed-orientation"
                        name="orientation"
                        value={draft.orientation}
                        onChange={(e) =>
                          updateDraft(
                            { orientation: e.target.value as OrientationChoice },
                            { immediate: true, forceGlobal: true }
                          )
                        }
                      >
                        <option value="auto">Auto</option>
                        <option value="portrait">Portrait</option>
                        <option value="landscape">Landscape</option>
                      </Select>
                    </div>
                  </div>

                  {draft.page_size === "custom" && (
                    <div className="grid grid-cols-2 gap-2.5">
                      <div className="space-y-1">
                        <Label htmlFor="ed-custom-w">Custom width (pt)</Label>
                        <Input
                          id="ed-custom-w"
                          name="custom_width"
                          type="number"
                          step="any"
                          min={144}
                          max={2880}
                          value={round1(draft.custom_width ?? 595)}
                          onChange={(e) =>
                            updateDraft(
                              { custom_width: round1(Number(e.target.value)) },
                              { forceGlobal: true }
                            )
                          }
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="ed-custom-h">Custom height (pt)</Label>
                        <Input
                          id="ed-custom-h"
                          name="custom_height"
                          type="number"
                          step="any"
                          min={144}
                          max={2880}
                          value={round1(draft.custom_height ?? 842)}
                          onChange={(e) =>
                            updateDraft(
                              { custom_height: round1(Number(e.target.value)) },
                              { forceGlobal: true }
                            )
                          }
                        />
                      </div>
                    </div>
                  )}

                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <Label htmlFor="ed-bg-opacity">Background opacity</Label>
                      <span className="font-mono text-ink">
                        {Math.round(draft.background_opacity * 100)}%
                      </span>
                    </div>
                    <input
                      id="ed-bg-opacity"
                      name="background_opacity"
                      type="range"
                      min="0.05"
                      max="1"
                      step="0.05"
                      value={draft.background_opacity}
                      onChange={(e) =>
                        updateDraft(
                          { background_opacity: Number(e.target.value) },
                          { forceGlobal: true }
                        )
                      }
                      className="w-full accent-cobalt-600"
                    />
                  </div>

                  <label
                    htmlFor="ed-page-num"
                    className="flex items-center gap-2 text-xs text-ink cursor-pointer"
                  >
                    <input
                      id="ed-page-num"
                      name="page_numbering_enabled"
                      type="checkbox"
                      checked={draft.page_numbering_enabled}
                      onChange={(e) =>
                        updateDraft(
                          { page_numbering_enabled: e.target.checked },
                          { immediate: true, forceGlobal: true }
                        )
                      }
                      className="rounded border-borderSubtle text-cobalt-600"
                    />
                    Include page numbering
                  </label>

                  {draft.page_numbering_enabled && (
                    <div className="space-y-1">
                      <Label htmlFor="ed-page-num-fmt">Page number format</Label>
                      <Input
                        id="ed-page-num-fmt"
                        name="page_numbering_format"
                        value={draft.page_numbering_format}
                        placeholder="Page {page} of {total}"
                        onChange={(e) =>
                          updateDraft(
                            { page_numbering_format: e.target.value },
                            { forceGlobal: true }
                          )
                        }
                      />
                    </div>
                  )}
                </div>
              </>
            ) : (
              /* Validation Panel */
              <div className="space-y-4">
                {job.validation_report ? (
                  <>
                    <div
                      className={cn(
                        "rounded-xl border p-3.5 space-y-1",
                        job.validation_report.error_count > 0
                          ? "border-red-200 bg-red-50"
                          : job.validation_report.warning_count > 0
                          ? "border-amber-200 bg-amber-50"
                          : "border-emerald-200 bg-emerald-50"
                      )}
                    >
                      <div className="flex items-center gap-2 text-sm font-semibold">
                        {job.validation_report.error_count > 0 ? (
                          <ShieldAlert className="h-4 w-4 text-red-600" />
                        ) : job.validation_report.warning_count > 0 ? (
                          <AlertTriangle className="h-4 w-4 text-amber-700" />
                        ) : (
                          <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                        )}
                        <span className="capitalize">
                          {job.validation_report.overall_severity}
                        </span>
                      </div>
                      <p className="text-xs text-ink/80">{job.validation_report.summary}</p>
                    </div>

                    {suggestions.length > 0 && (
                      <div className="space-y-2">
                        <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                          Recommended fixes
                        </div>
                        {suggestions.map((sug) => (
                          <div
                            key={sug.id}
                            className="rounded-lg border border-cobalt-100 bg-cobalt-50/70 p-3 space-y-2"
                          >
                            <div className="flex items-start gap-2 text-xs font-medium text-ink">
                              <Sparkles className="h-3.5 w-3.5 text-cobalt-600 shrink-0 mt-0.5" />
                              {sug.title}
                            </div>
                            <p className="text-[11px] text-slateMuted">{sug.reason}</p>
                            <Button
                              size="sm"
                              variant="default"
                              onClick={() =>
                                updateDraft(sug.recommended_patch, {
                                  immediate: true,
                                  forceGlobal: true,
                                })
                              }
                            >
                              Apply adjustment
                            </Button>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="space-y-2">
                      <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                        Detailed findings ({issues.length})
                      </div>
                      {issues.length === 0 ? (
                        <div className="rounded-lg border border-borderSubtle bg-pearl p-4 text-xs text-slateMuted">
                          No boundary overflows, header/footer collisions, blank pages, or missing
                          fonts detected.
                        </div>
                      ) : (
                        issues.map((iss, idx) => (
                          <div
                            key={`${iss.code}-${idx}`}
                            className="rounded-lg border border-borderSubtle bg-pearl p-3 space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <Badge
                                variant={iss.severity === "error" ? "danger" : "warning"}
                                title={iss.code}
                              >
                                {formatIssueCode(iss.code)}
                              </Badge>
                              {iss.page_number && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setCurrentPage(iss.page_number!);
                                    setMobilePanel("canvas");
                                  }}
                                  className="text-[11px] font-medium text-cobalt-600 hover:underline"
                                >
                                  Page {iss.page_number}
                                </button>
                              )}
                            </div>
                            <p className="text-xs text-ink">{iss.message}</p>
                            {iss.suggestion && (
                              <p className="text-[11px] text-slateMuted">{iss.suggestion}</p>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </>
                ) : (
                  <p className="text-xs text-slateMuted">
                    Run processing to inspect page-level layout validation.
                  </p>
                )}
              </div>
            )}
          </div>
        </aside>
      </div>
    </AppShell>
  );
}
