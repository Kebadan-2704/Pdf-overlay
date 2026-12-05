"use client";

import React, { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import type { ValidationIssue } from "@/types/api";
import { cn } from "@/lib/utils";

let pdfjsPromise: Promise<typeof import("pdfjs-dist")> | null = null;

async function getPdfJs() {
  if (!pdfjsPromise) {
    pdfjsPromise = import("pdfjs-dist").then((mod) => {
      mod.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
      return mod;
    });
  }
  return pdfjsPromise;
}

function isCancelledError(err: unknown): boolean {
  return (
    err instanceof Error &&
    (err.name === "RenderingCancelledException" ||
      err.message.toLowerCase().includes("rendering cancelled"))
  );
}

export function usePdfDocument(pdfUrl: string | null) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [numPages, setNumPages] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const activeDocRef = useRef<PDFDocumentProxy | null>(null);

  useEffect(() => {
    let active = true;

    if (!pdfUrl) {
      const old = activeDocRef.current;
      activeDocRef.current = null;
      setDoc(null);
      setNumPages(0);
      if (old) void old.destroy().catch(() => {});
      return;
    }

    setLoading(true);
    setError(null);

    getPdfJs()
      .then((pdfjs) => pdfjs.getDocument({ url: pdfUrl }).promise)
      .then((loaded) => {
        if (!active) {
          void loaded.destroy().catch(() => {});
          return;
        }
        const previousDoc = activeDocRef.current;
        activeDocRef.current = loaded;
        setDoc(loaded);
        setNumPages(loaded.numPages);
        if (previousDoc && previousDoc !== loaded) {
          setTimeout(() => {
            try {
              void previousDoc.destroy().catch(() => {});
            } catch {
              // ignore already-destroyed transport
            }
          }, 180);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to render PDF preview.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [pdfUrl]);

  useEffect(() => {
    return () => {
      const current = activeDocRef.current;
      activeDocRef.current = null;
      if (current) {
        try {
          void current.destroy().catch(() => {});
        } catch {
          // ignore
        }
      }
    };
  }, []);

  return { doc, numPages, loading, error };
}

export function PdfThumbnailItem({
  pdfDoc,
  pageNumber,
  selected,
  issueSeverity,
  hasOverride = false,
  onSelect,
}: {
  pdfDoc: PDFDocumentProxy;
  pageNumber: number;
  selected: boolean;
  issueSeverity?: "error" | "warning" | null;
  hasOverride?: boolean;
  onSelect: () => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [aspectRatio, setAspectRatio] = useState("595 / 842");

  useEffect(() => {
    let cancelled = false;
    let renderTask: { cancel: () => void; promise: Promise<void> } | null = null;

    if (pageNumber < 1 || pageNumber > pdfDoc.numPages) return;

    try {
      pdfDoc
        .getPage(pageNumber)
        .then((page) => {
          if (cancelled || !canvasRef.current) return;
          const vp0 = page.getViewport({ scale: 1 });
          setAspectRatio(`${vp0.width.toFixed(2)} / ${vp0.height.toFixed(2)}`);
          const targetWidth = 148;
          const scale = targetWidth / vp0.width;
          const viewport = page.getViewport({ scale });
          const canvas = canvasRef.current;
          const dpr = Math.min(window.devicePixelRatio || 1, 2);
          canvas.width = Math.floor(viewport.width * dpr);
          canvas.height = Math.floor(viewport.height * dpr);
          canvas.style.width = "100%";
          canvas.style.height = "100%";

          const ctx = canvas.getContext("2d");
          if (!ctx) return;
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          renderTask = page.render({ canvasContext: ctx, viewport });
          renderTask.promise.catch((err) => {
            if (!isCancelledError(err)) {
              // ignore unmounted canvas draws
            }
          });
        })
        .catch(() => {});
    } catch {
      // ignore synchronously destroyed proxy races
    }

    return () => {
      cancelled = true;
      if (renderTask) {
        try {
          renderTask.cancel();
        } catch {
          // ignore
        }
      }
    };
  }, [pdfDoc, pageNumber]);

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-current={selected ? "page" : undefined}
      aria-label={`Select page ${pageNumber}${hasOverride ? ", custom page override active" : ""}${
        issueSeverity ? `, validation ${issueSeverity}` : ""
      }`}
      className={cn(
        "group relative w-full rounded-lg border p-2 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-600",
        selected
          ? "border-cobalt-600 bg-cobalt-50/70 ring-1 ring-cobalt-600/30"
          : "border-borderSubtle bg-surface hover:border-slate-300"
      )}
    >
      <div
        className="w-full overflow-hidden rounded border border-borderSubtle bg-white"
        style={{ aspectRatio }}
      >
        <canvas ref={canvasRef} className="block h-full w-full" />
      </div>
      <div className="mt-1.5 flex items-center justify-between px-0.5 text-xs">
        <span
          className={cn(
            "font-mono font-medium",
            selected ? "text-cobalt-700" : "text-slateMuted"
          )}
        >
          Page {pageNumber}
        </span>
        <span className="flex items-center gap-1">
          {hasOverride && (
            <span
              className="h-2 w-2 rounded-full bg-cobalt-600"
              title="Custom per-page override"
            />
          )}
          {issueSeverity === "error" && (
            <span className="h-2 w-2 rounded-full bg-red-500" title="Validation error on page" />
          )}
          {issueSeverity === "warning" && (
            <span
              className="h-2 w-2 rounded-full bg-amber-500"
              title="Validation warning on page"
            />
          )}
        </span>
      </div>
    </button>
  );
}

export function PdfStageCanvas({
  pdfDoc,
  pageNumber,
  zoom,
  showGuides,
  margins,
  issues,
  interactiveDrag,
  onPageSizeDetected,
  onDragDelta,
}: {
  pdfDoc: PDFDocumentProxy;
  pageNumber: number;
  zoom: number;
  showGuides: boolean;
  margins: { top: number; bottom: number; left: number; right: number };
  issues: ValidationIssue[];
  interactiveDrag: boolean;
  onPageSizeDetected?: (widthPt: number, heightPt: number) => void;
  onDragDelta?: (dxPt: number, dyPt: number) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pageDim, setPageDim] = useState<{
    widthPt: number;
    heightPt: number;
  }>({
    widthPt: 595.28,
    heightPt: 841.89,
  });
  const [dragOffset, setDragOffset] = useState<{ x: number; y: number } | null>(null);
  const dragStartRef = useRef<{ clientX: number; clientY: number } | null>(null);

  const widthPx = Math.max(120, Math.floor(pageDim.widthPt * zoom));
  const heightPx = Math.max(160, Math.floor(pageDim.heightPt * zoom));

  useEffect(() => {
    let cancelled = false;
    let renderTask: { cancel: () => void; promise: Promise<void> } | null = null;

    if (pageNumber < 1 || pageNumber > pdfDoc.numPages) return;

    try {
      pdfDoc
        .getPage(pageNumber)
        .then((page) => {
          if (cancelled || !canvasRef.current) return;
          const vpBase = page.getViewport({ scale: 1 });
          setPageDim({ widthPt: vpBase.width, heightPt: vpBase.height });
          onPageSizeDetected?.(vpBase.width, vpBase.height);

          const viewport = page.getViewport({ scale: zoom });
          const canvas = canvasRef.current;
          const dpr = Math.min(window.devicePixelRatio || 1, 2);

          canvas.width = Math.floor(viewport.width * dpr);
          canvas.height = Math.floor(viewport.height * dpr);
          canvas.style.width = `${Math.floor(viewport.width)}px`;
          canvas.style.height = `${Math.floor(viewport.height)}px`;

          const ctx = canvas.getContext("2d");
          if (!ctx) return;
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          renderTask = page.render({ canvasContext: ctx, viewport });
          renderTask.promise.catch((err) => {
            if (!isCancelledError(err)) {
              // ignore unmounted canvas draw errors
            }
          });
        })
        .catch(() => {});
    } catch {
      // ignore synchronously destroyed proxy races
    }

    return () => {
      cancelled = true;
      if (renderTask) {
        try {
          renderTask.cancel();
        } catch {
          // ignore
        }
      }
    };
  }, [pdfDoc, pageNumber, zoom, onPageSizeDetected]);

  const scaleX = widthPx / Math.max(pageDim.widthPt, 1);
  const scaleY = heightPx / Math.max(pageDim.heightPt, 1);

  function releaseCapture(el: HTMLDivElement, pointerId: number) {
    try {
      if (el.hasPointerCapture(pointerId)) {
        el.releasePointerCapture(pointerId);
      }
    } catch {
      // ignore unsupported capture release
    }
  }

  function handlePointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (!interactiveDrag) return;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
    dragStartRef.current = { clientX: e.clientX, clientY: e.clientY };
    setDragOffset({ x: 0, y: 0 });
  }

  function handlePointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!interactiveDrag || !dragStartRef.current) return;
    setDragOffset({
      x: e.clientX - dragStartRef.current.clientX,
      y: e.clientY - dragStartRef.current.clientY,
    });
  }

  function handlePointerUp(e: React.PointerEvent<HTMLDivElement>) {
    releaseCapture(e.currentTarget, e.pointerId);
    if (!interactiveDrag || !dragStartRef.current) return;
    const dxPx = e.clientX - dragStartRef.current.clientX;
    const dyPx = e.clientY - dragStartRef.current.clientY;
    dragStartRef.current = null;
    setDragOffset(null);
    if (Math.abs(dxPx) >= 2 || Math.abs(dyPx) >= 2) {
      onDragDelta?.(
        Math.round((dxPx / scaleX) * 10) / 10,
        Math.round((dyPx / scaleY) * 10) / 10
      );
    }
  }

  function handlePointerCancel(e: React.PointerEvent<HTMLDivElement>) {
    releaseCapture(e.currentTarget, e.pointerId);
    dragStartRef.current = null;
    setDragOffset(null);
  }

  const pageIssues = issues.filter(
    (i) => i.page_number === pageNumber && Array.isArray(i.bbox) && i.bbox.length === 4
  );

  return (
    <div
      className={cn(
        "relative inline-block shrink-0 rounded bg-white shadow-sheet border border-borderSubtle select-none overflow-hidden",
        interactiveDrag && "cursor-grab active:cursor-grabbing touch-none"
      )}
      style={{
        width: `${widthPx}px`,
        height: `${heightPx}px`,
      }}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerCancel}
    >
      <canvas ref={canvasRef} className="block rounded" />

      {dragOffset && (
        <div
          className="pointer-events-none absolute border-2 border-dashed border-cobalt-600 bg-cobalt-500/10 rounded"
          style={{
            left: `${margins.left * scaleX + dragOffset.x}px`,
            top: `${margins.top * scaleY + dragOffset.y}px`,
            width: `${Math.max(20, (pageDim.widthPt - margins.left - margins.right) * scaleX)}px`,
            height: `${Math.max(20, (pageDim.heightPt - margins.top - margins.bottom) * scaleY)}px`,
          }}
        />
      )}

      {showGuides && (
        <div className="pointer-events-none absolute inset-0">
          <div
            className="absolute left-0 right-0 top-0 bg-amber-500/10 border-b border-dashed border-amber-500/70 overflow-hidden"
            style={{ height: `${margins.top * scaleY}px` }}
          >
            <span className="m-1.5 inline-block rounded bg-amber-100/95 px-1.5 py-0.5 text-[10px] font-medium text-amber-900 whitespace-nowrap">
              Header ({Math.round(margins.top)}pt)
            </span>
          </div>

          <div
            className="absolute left-0 right-0 bottom-0 bg-amber-500/10 border-t border-dashed border-amber-500/70 flex items-end overflow-hidden"
            style={{ height: `${margins.bottom * scaleY}px` }}
          >
            <span className="m-1.5 inline-block rounded bg-amber-100/95 px-1.5 py-0.5 text-[10px] font-medium text-amber-900 whitespace-nowrap">
              Footer ({Math.round(margins.bottom)}pt)
            </span>
          </div>

          <div
            className="absolute border border-cobalt-500/70"
            style={{
              left: `${margins.left * scaleX}px`,
              top: `${margins.top * scaleY}px`,
              right: `${margins.right * scaleX}px`,
              bottom: `${margins.bottom * scaleY}px`,
            }}
          />

          {pageIssues.map((iss, idx) => {
            const [x0, y0, x1, y1] = iss.bbox!;
            return (
              <div
                key={`${iss.code}-${idx}`}
                className={cn(
                  "absolute border-2 rounded-sm",
                  iss.severity === "error"
                    ? "border-red-500 bg-red-500/10"
                    : "border-amber-500 bg-amber-500/10"
                )}
                style={{
                  left: `${x0 * scaleX}px`,
                  top: `${y0 * scaleY}px`,
                  width: `${Math.max(8, (x1 - x0) * scaleX)}px`,
                  height: `${Math.max(8, (y1 - y0) * scaleY)}px`,
                }}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
