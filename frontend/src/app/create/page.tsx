"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  FileText,
  Layers,
  Sparkles,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { api, ApiError, resolveBackendUrl } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { cn, formatBytes } from "@/lib/utils";
import type { LetterheadTemplate, PlacementModeChoice } from "@/types/api";

const ALLOWED_CONTENT_EXTS = new Set(["pdf", "docx", "txt"]);
const ALLOWED_TEMPLATE_EXTS = new Set(["pdf", "png", "jpg", "jpeg"]);

export default function CreateDocumentPage() {
  const router = useRouter();
  const [templates, setTemplates] = useState<LetterheadTemplate[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>("");
  const [useContinuation, setUseContinuation] = useState(false);
  const [continuationTemplateId, setContinuationTemplateId] = useState<string>("");

  const [newTplFile, setNewTplFile] = useState<File | null>(null);
  const [newTplName, setNewTplName] = useState("");
  const [uploadingTpl, setUploadingTpl] = useState(false);

  const [contentFile, setContentFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [processingMode, setProcessingMode] = useState<"pdf_overlay" | "smart_reflow">("pdf_overlay");
  const [placementMode, setPlacementMode] = useState<PlacementModeChoice>("fit_safe_area");
  const [pageNumbering, setPageNumbering] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [libreofficeAvailable, setLibreofficeAvailable] = useState(true);

  useEffect(() => {
    Promise.all([api.listTemplates(), api.health().catch(() => null)])
      .then(([list, health]) => {
        setTemplates(list);
        const def = list.find((t) => t.is_default) ?? list[0];
        if (def) {
          setSelectedTemplateId(def.id);
          setContinuationTemplateId(def.id);
        }
        if (health) {
          setLibreofficeAvailable(health.libreoffice_available);
        }
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load saved templates.")
      );
  }, []);

  function handleContentFileChange(file: File | null) {
    setError(null);
    if (!file) {
      setContentFile(null);
      return;
    }
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    if (!ALLOWED_CONTENT_EXTS.has(ext)) {
      setError(`Unsupported file "${file.name}". Please upload a PDF, DOCX, or TXT document.`);
      return;
    }
    if (!libreofficeAvailable && ext !== "pdf") {
      setError(
        `This edition is configured for PDF Overlay only (.pdf). "${file.name}" requires LibreOffice.`
      );
      return;
    }
    setContentFile(file);
    if (ext === "pdf") {
      setProcessingMode("pdf_overlay");
    } else {
      setProcessingMode("smart_reflow");
    }
  }

  function handleTemplateFileSelect(file: File | null) {
    if (!file) {
      setNewTplFile(null);
      return;
    }
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    if (!ALLOWED_TEMPLATE_EXTS.has(ext)) {
      setError(`Unsupported template "${file.name}". Allowed formats: PDF, PNG, JPG.`);
      return;
    }
    setError(null);
    setNewTplFile(file);
  }

  async function handleInlineTemplateUpload() {
    if (!newTplFile) return;
    setError(null);
    setUploadingTpl(true);
    try {
      const fd = new FormData();
      fd.append("file", newTplFile);
      if (newTplName.trim()) fd.append("name", newTplName.trim());
      if (templates.length === 0) fd.append("is_default", "true");
      const created = await api.uploadTemplate(fd);
      setTemplates((prev) => [created, ...prev]);
      setSelectedTemplateId(created.id);
      if (!continuationTemplateId) setContinuationTemplateId(created.id);
      setNewTplFile(null);
      setNewTplName("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Template upload failed.");
    } finally {
      setUploadingTpl(false);
    }
  }

  async function handleCompose() {
    if (!selectedTemplateId) {
      setError("Please select or upload a letterhead template first.");
      return;
    }
    if (!contentFile) {
      setError("Please choose a PDF, DOCX, or TXT content document.");
      return;
    }

    const ext = contentFile.name.split(".").pop()?.toLowerCase();
    if (ext === "pdf" && processingMode !== "pdf_overlay") {
      setError("Fixed-layout PDFs must use Engine A (PDF Overlay) rather than reflow.");
      return;
    }
    if ((ext === "docx" || ext === "txt") && processingMode !== "smart_reflow") {
      setError("Editable DOCX and TXT documents must use Engine B (Smart Document Reflow).");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const docForm = new FormData();
      docForm.append("file", contentFile);
      docForm.append("template_id", selectedTemplateId);
      if (useContinuation && continuationTemplateId) {
        docForm.append("continuation_template_id", continuationTemplateId);
      }
      docForm.append("processing_mode", processingMode);

      const uploadedDoc = await api.uploadDocument(docForm);
      const activeTpl = templates.find((t) => t.id === selectedTemplateId);
      const safe = activeTpl?.safe_area_json;

      const job = await api.createJob({
        document_id: uploadedDoc.id,
        processing_mode: processingMode,
        settings: {
          first_template_id: selectedTemplateId,
          continuation_template_id: useContinuation ? continuationTemplateId : null,
          use_continuation_template: useContinuation,
          placement_mode: processingMode === "smart_reflow" ? "contain_page" : placementMode,
          page_numbering_enabled: pageNumbering,
          margin_top: safe?.top ?? 116,
          margin_bottom: safe?.bottom ?? 112,
          margin_left: safe?.left ?? 42,
          margin_right: safe?.right ?? 42,
        },
      });

      router.push(getEditorHref(job.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to compose document.");
    } finally {
      setSubmitting(false);
    }
  }

  const contentExt = contentFile?.name.split(".").pop()?.toLowerCase();

  return (
    <AppShell>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Create Document</h1>
        <p className="text-sm text-slateMuted">
          Pair a saved company letterhead with a formatted PDF or editable DOCX/TXT file.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Step 1: Letterhead Template */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle as="h2" className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-cobalt-600" />
                1. Permanent letterhead
              </CardTitle>
              <Badge variant="blue" className="shrink-0 whitespace-nowrap">
                {templates.length} saved
              </Badge>
            </div>
            <CardDescription>
              Select an existing template or upload a PDF, PNG, or JPG letterhead.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {templates.length > 0 && (
              <div className="space-y-2">
                <Label htmlFor="tpl-select">First-page letterhead template</Label>
                <Select
                  id="tpl-select"
                  value={selectedTemplateId}
                  onChange={(e) => setSelectedTemplateId(e.target.value)}
                >
                  {templates.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.page_size_name} · {t.orientation})
                    </option>
                  ))}
                </Select>
              </div>
            )}

            {selectedTemplateId && (
              <div className="flex items-center gap-3 rounded-lg border border-borderSubtle bg-pearl p-3">
                {(() => {
                  const active = templates.find((t) => t.id === selectedTemplateId);
                  const url = resolveBackendUrl(active?.preview_url);
                  return (
                    <>
                      <div className="h-16 w-12 shrink-0 overflow-hidden rounded border border-borderSubtle bg-white flex items-center justify-center">
                        {url ? (
                          <img
                            src={url}
                            alt={`${active?.name ?? "Selected template"} letterhead preview`}
                            className="h-full w-full object-contain"
                          />
                        ) : (
                          <Layers className="h-4 w-4 text-slate-400" />
                        )}
                      </div>
                      <div className="text-xs space-y-1 min-w-0">
                        <div className="font-medium text-ink truncate">{active?.name}</div>
                        <div className="text-slateMuted font-mono">
                          {active?.page_width.toFixed(0)} × {active?.page_height.toFixed(0)} pt ·
                          safe margins {Math.round(active?.safe_area_json.top ?? 100)}/
                          {Math.round(active?.safe_area_json.bottom ?? 85)} pt
                        </div>
                      </div>
                    </>
                  );
                })()}
              </div>
            )}

            <label
              htmlFor="create-use-continuation"
              className="flex items-center gap-2 text-xs text-ink cursor-pointer"
            >
              <input
                id="create-use-continuation"
                type="checkbox"
                checked={useContinuation}
                onChange={(e) => setUseContinuation(e.target.checked)}
                className="rounded border-borderSubtle text-cobalt-600 focus:ring-cobalt-600"
              />
              Use a separate letterhead for continuation pages (page 2+)
            </label>

            {useContinuation && templates.length > 0 && (
              <div className="space-y-1.5">
                <Label htmlFor="cont-tpl-select">Continuation-page template</Label>
                <Select
                  id="cont-tpl-select"
                  value={continuationTemplateId}
                  onChange={(e) => setContinuationTemplateId(e.target.value)}
                >
                  {templates.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.page_size_name})
                    </option>
                  ))}
                </Select>
              </div>
            )}

            <div className="border-t border-borderSubtle pt-4 space-y-2.5">
              <div className="text-xs font-medium text-slateMuted">
                Quick upload new letterhead (PDF / PNG / JPG)
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="quick-tpl-name">Template name (optional)</Label>
                  <Input
                    id="quick-tpl-name"
                    placeholder="Corporate Letterhead"
                    value={newTplName}
                    onChange={(e) => setNewTplName(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="quick-tpl-file">Letterhead file</Label>
                  <Input
                    id="quick-tpl-file"
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    onChange={(e) => handleTemplateFileSelect(e.target.files?.[0] ?? null)}
                  />
                </div>
              </div>
              {newTplFile && (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void handleInlineTemplateUpload()}
                  disabled={uploadingTpl}
                >
                  <Upload className="h-3.5 w-3.5" />
                  {uploadingTpl ? "Inspecting & saving…" : "Save letterhead template"}
                </Button>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Step 2: Content Upload & Engine Selection */}
        <Card>
          <CardHeader>
            <CardTitle as="h2" className="flex items-center gap-2">
              <FileText className="h-4 w-4 text-cobalt-600" />
              2. Changing content document
            </CardTitle>
            <CardDescription>
              {libreofficeAvailable
                ? "Drag and drop or choose a formatted PDF or an editable DOCX / TXT document."
                : "Drag and drop or choose a formatted PDF document to overlay onto your letterhead."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <label
              htmlFor="create-content-file"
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
                const dropped = e.dataTransfer?.files?.[0] ?? null;
                handleContentFileChange(dropped);
              }}
              className={cn(
                "flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center cursor-pointer transition-colors focus-within:ring-2 focus-within:ring-cobalt-600 focus-within:border-cobalt-600",
                dragActive
                  ? "border-cobalt-600 bg-cobalt-50/70"
                  : "border-borderSubtle bg-pearl/70 hover:border-cobalt-500/60"
              )}
            >
              <Upload className="h-7 w-7 text-cobalt-600 mb-2" />
              <span className="text-sm font-medium text-ink">
                {contentFile
                  ? contentFile.name
                  : libreofficeAvailable
                  ? "Drop or choose PDF, DOCX, or TXT file"
                  : "Drop or choose PDF document"}
              </span>
              <span className="text-xs text-slateMuted mt-1">
                {contentFile
                  ? `${formatBytes(contentFile.size)} · Ready to compose`
                  : "Maximum 50 MB · Processed locally in private storage"}
              </span>
              <input
                id="create-content-file"
                type="file"
                accept={libreofficeAvailable ? ".pdf,.docx,.txt" : ".pdf"}
                className="sr-only"
                onChange={(e) => handleContentFileChange(e.target.files?.[0] ?? null)}
              />
            </label>

            {/* Processing Engine Selection */}
            <div className="space-y-2">
              <div className="text-xs font-medium text-slateMuted">Processing engine</div>
              <div
                className={cn(
                  "grid grid-cols-1 gap-3",
                  libreofficeAvailable && "sm:grid-cols-2"
                )}
              >
                <button
                  type="button"
                  onClick={() => setProcessingMode("pdf_overlay")}
                  disabled={contentExt === "docx" || contentExt === "txt"}
                  className={cn(
                    "rounded-xl border p-3.5 text-left transition-all disabled:opacity-55",
                    processingMode === "pdf_overlay"
                      ? "border-cobalt-600 bg-cobalt-50/70 ring-1 ring-cobalt-600/30"
                      : "border-borderSubtle bg-surface hover:border-slate-300"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold text-ink">PDF Overlay</span>
                    {processingMode === "pdf_overlay" && (
                      <CheckCircle2 className="h-4 w-4 text-cobalt-600" />
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slateMuted">
                    Engine A · Preserves vector text, tables, forms &amp; signatures intact over
                    letterhead.
                  </p>
                </button>

                {libreofficeAvailable && (
                  <button
                    type="button"
                    onClick={() => setProcessingMode("smart_reflow")}
                    disabled={contentExt === "pdf"}
                    className={cn(
                      "rounded-xl border p-3.5 text-left transition-all disabled:opacity-55",
                      processingMode === "smart_reflow"
                        ? "border-cobalt-600 bg-cobalt-50/70 ring-1 ring-cobalt-600/30"
                        : "border-borderSubtle bg-surface hover:border-slate-300"
                    )}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-ink">Smart Reflow</span>
                      {processingMode === "smart_reflow" && (
                        <CheckCircle2 className="h-4 w-4 text-cobalt-600" />
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slateMuted">
                      Engine B · Reflows DOCX/TXT inside safe margins with automatic continuation
                      pages.
                    </p>
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {processingMode === "pdf_overlay" ? (
                <div className="space-y-1.5">
                  <Label htmlFor="placement-select">Placement behavior</Label>
                  <Select
                    id="placement-select"
                    value={placementMode}
                    onChange={(e) => setPlacementMode(e.target.value as PlacementModeChoice)}
                  >
                    <option value="fit_safe_area">Fit safely inside margins</option>
                    <option value="contain_page">Contain full page (1:1 margins)</option>
                    <option value="custom">Custom offset &amp; scale</option>
                  </Select>
                </div>
              ) : (
                <div className="rounded-lg border border-borderSubtle bg-pearl px-3 py-2 text-xs text-slateMuted">
                  Smart Reflow automatically constrains paginated DOCX/TXT content inside your
                  template&apos;s header and footer safe margins.
                </div>
              )}

              <div className="flex items-end pb-2">
                <label
                  htmlFor="create-page-numbering"
                  className="flex items-center gap-2 text-xs text-ink cursor-pointer"
                >
                  <input
                    id="create-page-numbering"
                    type="checkbox"
                    checked={pageNumbering}
                    onChange={(e) => setPageNumbering(e.target.checked)}
                    className="rounded border-borderSubtle text-cobalt-600 focus:ring-cobalt-600"
                  />
                  Add optional page numbers
                </label>
              </div>
            </div>

            <div className="space-y-2">
              <Button
                size="lg"
                className="w-full"
                onClick={() => void handleCompose()}
                disabled={submitting || !contentFile || !selectedTemplateId}
              >
                <Sparkles className="h-4 w-4" />
                {submitting ? "Composing & validating…" : "Compose document & open Editor"}
              </Button>
              {(!selectedTemplateId || !contentFile) && (
                <p className="text-center text-xs text-slateMuted">
                  {!selectedTemplateId
                    ? "Upload or select a letterhead template in Step 1 first."
                    : "Choose or drop a PDF, DOCX, or TXT content file above to enable composition."}
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
