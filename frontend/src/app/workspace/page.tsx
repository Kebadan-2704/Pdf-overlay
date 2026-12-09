"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  FolderUp,
  Layers,
  Loader2,
  Play,
  SlidersHorizontal,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label, Select } from "@/components/ui/input";
import { api, ApiError, resolveBackendUrl } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { cn, formatBytes, pluralize } from "@/lib/utils";
import type { LetterheadTemplate, ProcessingJob } from "@/types/api";

const ALLOWED_EXTS = new Set(["pdf", "docx", "txt"]);
const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

export default function UploadWorkspacePage() {
  const [templates, setTemplates] = useState<LetterheadTemplate[]>([]);
  const [templateId, setTemplateId] = useState<string>("");
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const [batchJobs, setBatchJobs] = useState<ProcessingJob[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [libreofficeAvailable, setLibreofficeAvailable] = useState(true);

  useEffect(() => {
    Promise.all([api.listTemplates(), api.health().catch(() => null)])
      .then(([list, health]) => {
        setTemplates(list);
        const def = list.find((t) => t.is_default) ?? list[0];
        if (def) setTemplateId(def.id);
        if (health) setLibreofficeAvailable(health.libreoffice_available);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load letterhead templates.")
      );
  }, []);

  const hasPendingJobs = useMemo(
    () => batchJobs.some((j) => !TERMINAL_STATUSES.has(j.status)),
    [batchJobs]
  );

  useEffect(() => {
    if (!hasPendingJobs) return;
    let active = true;
    const timer = setInterval(() => {
      const pending = batchJobs.filter((j) => !TERMINAL_STATUSES.has(j.status));
      if (pending.length === 0) return;
      void Promise.all(pending.map((j) => api.getJob(j.id).catch(() => j))).then(
        (updated) => {
          if (!active) return;
          const byId = new Map(updated.map((u) => [u.id, u]));
          setBatchJobs((prev) => prev.map((j) => byId.get(j.id) ?? j));
        }
      );
    }, 1200);

    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [hasPendingJobs, batchJobs]);

  function addFiles(fileList: FileList | null) {
    if (!fileList) return;
    const valid: File[] = [];
    const rejected: string[] = [];
    for (const f of Array.from(fileList)) {
      const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
      if (ALLOWED_EXTS.has(ext) && (libreofficeAvailable || ext === "pdf")) {
        valid.push(f);
      } else {
        rejected.push(f.name);
      }
    }
    if (rejected.length > 0) {
      setError(
        libreofficeAvailable
          ? `Unsupported file format (${rejected.join(", ")}). Only PDF, DOCX, and TXT files can be staged.`
          : `PDF Overlay mode accepts .pdf files only (${rejected.join(", ")} skipped).`
      );
    } else {
      setError(null);
    }
    if (valid.length > 0) {
      setQueuedFiles((prev) => [...prev, ...valid].slice(0, 25));
    }
  }

  async function runBatch() {
    if (!templateId) {
      setError("Select a letterhead template before running batch composition.");
      return;
    }
    if (queuedFiles.length === 0) {
      setError("Add one or more PDF, DOCX, or TXT files.");
      return;
    }

    setError(null);
    setRunning(true);
    try {
      const tpl = templates.find((t) => t.id === templateId);
      const uploadedIds: string[] = [];

      for (const file of queuedFiles) {
        const ext = file.name.split(".").pop()?.toLowerCase();
        const mode = ext === "pdf" ? "pdf_overlay" : "smart_reflow";
        const fd = new FormData();
        fd.append("file", file);
        fd.append("template_id", templateId);
        fd.append("processing_mode", mode);
        const doc = await api.uploadDocument(fd);
        uploadedIds.push(doc.id);
      }

      const jobs = await api.createBatchJobs({
        document_ids: uploadedIds,
        settings: {
          first_template_id: templateId,
          placement_mode: "fit_safe_area",
          margin_top: tpl?.safe_area_json.top ?? 116,
          margin_bottom: tpl?.safe_area_json.bottom ?? 112,
          margin_left: tpl?.safe_area_json.left ?? 42,
          margin_right: tpl?.safe_area_json.right ?? 42,
        },
      });
      setBatchJobs(jobs);
      setQueuedFiles([]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Batch processing failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <AppShell>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Upload Workspace</h1>
          <p className="text-sm text-slateMuted">
            {libreofficeAvailable
              ? "Stage and compose single or batch documents (PDF, DOCX, TXT) onto a company letterhead."
              : "Stage and compose single or batch PDF documents onto a company letterhead."}
          </p>
        </div>
        <Link href="/templates" className={buttonVariants({ variant: "outline" })}>
          <Layers className="h-4 w-4" />
          Manage templates
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle as="h2">Target letterhead</CardTitle>
            <CardDescription>Applied underneath every staged document</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="ws-tpl">Select saved template</Label>
              <Select
                id="ws-tpl"
                value={templateId}
                onChange={(e) => setTemplateId(e.target.value)}
              >
                {templates.length === 0 && <option value="">No templates uploaded</option>}
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.page_size_name})
                  </option>
                ))}
              </Select>
            </div>
            {templateId &&
              (() => {
                const active = templates.find((t) => t.id === templateId);
                const url = resolveBackendUrl(active?.preview_url);
                return url ? (
                  <div className="rounded-lg border border-borderSubtle bg-white p-3 flex justify-center">
                    <img
                      src={url}
                      alt={`${active?.name ?? "Selected template"} letterhead preview`}
                      className="max-h-56 object-contain"
                    />
                  </div>
                ) : null;
              })()}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle as="h2">Staged documents</CardTitle>
            <CardDescription>
              {libreofficeAvailable
                ? "PDFs automatically route to PDF Overlay; DOCX and TXT route to Smart Reflow."
                : "Batch compose up to 25 PDF documents cleanly using Engine A (PDF Overlay)."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <label
              htmlFor="ws-batch-files"
              onDragEnter={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setDragActive(true);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setDragActive(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setDragActive(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                e.stopPropagation();
                setDragActive(false);
                addFiles(e.dataTransfer?.files ?? null);
              }}
              className={cn(
                "flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center cursor-pointer transition-colors focus-within:ring-2 focus-within:ring-cobalt-600 focus-within:border-cobalt-600",
                dragActive
                  ? "border-cobalt-600 bg-cobalt-50/70"
                  : "border-borderSubtle bg-pearl/70 hover:border-cobalt-500/60"
              )}
            >
              <FolderUp className="h-8 w-8 text-cobalt-600 mb-2" />
              <span className="text-sm font-medium text-ink">
                {libreofficeAvailable
                  ? "Drop or click to add PDF, DOCX, or TXT files"
                  : "Drop or click to add PDF files"}
              </span>
              <span className="text-xs text-slateMuted mt-1">
                Up to 25 files per batch · Original uploads remain untouched
              </span>
              <input
                id="ws-batch-files"
                type="file"
                multiple
                accept={libreofficeAvailable ? ".pdf,.docx,.txt" : ".pdf"}
                className="sr-only"
                onChange={(e) => addFiles(e.target.files)}
              />
            </label>

            {queuedFiles.length > 0 && (
              <div className="space-y-2">
                {queuedFiles.map((file, idx) => {
                  const ext = file.name.split(".").pop()?.toLowerCase();
                  return (
                    <div
                      key={`${file.name}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-lg border border-borderSubtle bg-surface px-3 py-2"
                    >
                      <div className="flex items-center gap-2.5 min-w-0 flex-wrap">
                        <Upload className="h-4 w-4 text-slateMuted shrink-0" />
                        <span className="truncate text-sm font-medium text-ink">{file.name}</span>
                        <Badge variant="neutral">{formatBytes(file.size)}</Badge>
                        <Badge variant="blue">
                          {ext === "pdf" ? "PDF Overlay" : "Smart Reflow"}
                        </Badge>
                      </div>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Remove ${file.name} from queue`}
                        onClick={() => setQueuedFiles((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="h-4 w-4 text-slateMuted" />
                      </Button>
                    </div>
                  );
                })}
                <div className="pt-2">
                  <Button
                    onClick={() => void runBatch()}
                    disabled={running || !templateId}
                    className="w-full"
                  >
                    <Play className="h-4 w-4" />
                    {running
                      ? "Processing documents…"
                      : `Compose ${pluralize(queuedFiles.length, "document")}`}
                  </Button>
                </div>
              </div>
            )}

            {batchJobs.length > 0 && (
              <div className="border-t border-borderSubtle pt-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slateMuted">
                    Batch processing results
                  </div>
                  {hasPendingJobs && (
                    <span className="inline-flex items-center gap-1.5 text-xs text-cobalt-600">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Updating job statuses…
                    </span>
                  )}
                </div>
                {batchJobs.map((job) => {
                  const dlUrl = resolveBackendUrl(job.download_url);
                  const isDone = job.status === "COMPLETED";
                  const isFailed = job.status === "FAILED";
                  return (
                    <div
                      key={job.id}
                      className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-lg border border-borderSubtle bg-pearl/60 px-3.5 py-2.5"
                    >
                      <div className="flex items-center gap-2 min-w-0 flex-wrap">
                        {isFailed ? (
                          <AlertTriangle className="h-4 w-4 text-red-600 shrink-0" />
                        ) : isDone ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                        ) : (
                          <Clock className="h-4 w-4 text-cobalt-600 shrink-0" />
                        )}
                        <span className="truncate text-sm font-medium text-ink">
                          {job.document?.original_filename ?? job.id}
                        </span>
                        <Badge
                          variant={
                            isFailed
                              ? "danger"
                              : !isDone
                              ? "blue"
                              : job.validation_report?.is_valid
                              ? "success"
                              : "warning"
                          }
                        >
                          {isDone
                            ? `${pluralize(job.page_count, "page")} · ${
                                job.validation_report?.overall_severity ?? "completed"
                              }`
                            : job.status}
                        </Badge>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <Link
                          href={getEditorHref(job.id)}
                          className={buttonVariants({ size: "sm", variant: "outline" })}
                        >
                          <SlidersHorizontal className="h-3.5 w-3.5" />
                          Edit
                        </Link>
                        {dlUrl && isDone && (
                          <a
                            href={dlUrl}
                            target="_blank"
                            rel="noreferrer"
                            className={buttonVariants({ size: "sm" })}
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
