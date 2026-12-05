"use client";

import React, { useEffect, useState } from "react";
import {
  Copy,
  Edit3,
  Layers,
  Loader2,
  ShieldCheck,
  Star,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { SafeZoneModal } from "@/components/templates/safe-zone-modal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input, Label } from "@/components/ui/input";
import { api, ApiError, resolveBackendUrl } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { LetterheadTemplate, SafeAreaConfig } from "@/types/api";

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<LetterheadTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [isDefault, setIsDefault] = useState(false);
  const [uploading, setUploading] = useState(false);

  const [editingSafeZone, setEditingSafeZone] = useState<LetterheadTemplate | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<LetterheadTemplate | null>(null);

  async function loadTemplates() {
    setLoading(true);
    try {
      const list = await api.listTemplates();
      setTemplates(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load templates.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTemplates();
  }, []);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (name.trim()) fd.append("name", name.trim());
      fd.append("is_default", String(isDefault || templates.length === 0));
      const created = await api.uploadTemplate(fd);
      setTemplates((prev) => [created, ...prev]);
      setFile(null);
      setName("");
      setIsDefault(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Template upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSaveSafeZones(tplId: string, safeArea: SafeAreaConfig) {
    const updated = await api.updateTemplate(tplId, { safe_area: safeArea });
    setTemplates((prev) => prev.map((t) => (t.id === tplId ? updated : t)));
  }

  async function handleRename(tplId: string) {
    if (!renameValue.trim()) return;
    setBusyId(tplId);
    setError(null);
    try {
      const updated = await api.updateTemplate(tplId, { name: renameValue.trim() });
      setTemplates((prev) => prev.map((t) => (t.id === tplId ? updated : t)));
      setRenamingId(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rename failed.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDuplicate(tpl: LetterheadTemplate) {
    setBusyId(tpl.id);
    setError(null);
    try {
      const clone = await api.duplicateTemplate(tpl.id);
      setTemplates((prev) => [clone, ...prev]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Duplicate failed.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleSetDefault(tpl: LetterheadTemplate) {
    setBusyId(tpl.id);
    setError(null);
    try {
      const updated = await api.updateTemplate(tpl.id, { is_default: true });
      setTemplates((prev) =>
        prev.map((t) => (t.id === tpl.id ? updated : { ...t, is_default: false }))
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    } finally {
      setBusyId(null);
    }
  }

  async function executeDelete() {
    if (!confirmDelete) return;
    const tplId = confirmDelete.id;
    setBusyId(tplId);
    setError(null);
    try {
      await api.deleteTemplate(tplId);
      setTemplates((prev) => prev.filter((t) => t.id !== tplId));
      setConfirmDelete(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AppShell>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Template Library</h1>
        <p className="text-sm text-slateMuted">
          Upload permanent company letterheads (PDF, PNG, JPG) and configure protected safe zones.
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

      {/* Upload Form Card */}
      <Card>
        <CardHeader>
          <CardTitle as="h2">Upload letterhead template</CardTitle>
          <CardDescription>
            Original artwork is preserved cleanly; page dimensions and header/footer safe areas are
            auto-detected.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleUpload} className="grid grid-cols-1 gap-4 md:grid-cols-4 items-end">
            <div className="space-y-1.5 min-w-0">
              <Label htmlFor="tpl-file">Letterhead file (PDF, PNG, JPG)</Label>
              <Input
                id="tpl-file"
                type="file"
                required
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="tpl-name">Template name</Label>
              <Input
                id="tpl-name"
                placeholder="e.g., Corporate A4 Letterhead"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <label
              htmlFor="tpl-default"
              className="flex items-center gap-2 text-xs text-ink pb-2.5 cursor-pointer"
            >
              <input
                id="tpl-default"
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
                className="rounded border-borderSubtle text-cobalt-600 focus:ring-cobalt-600"
              />
              Set as default template
            </label>
            <Button type="submit" disabled={!file || uploading}>
              <Upload className="h-4 w-4" />
              {uploading ? "Uploading…" : "Upload template"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Template Grid */}
      {loading ? (
        <div className="py-12 text-center text-sm text-slateMuted">Loading letterhead library…</div>
      ) : templates.length === 0 ? (
        <Card className="p-10 text-center space-y-2">
          <Layers className="mx-auto h-9 w-9 text-slate-400" />
          <div className="text-sm font-medium text-ink">No saved templates yet</div>
          <p className="text-xs text-slateMuted">
            Upload your first PDF, PNG, or JPG letterhead above to begin composing documents.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {templates.map((tpl) => {
            const thumbUrl = resolveBackendUrl(tpl.preview_url);
            const isBusy = busyId === tpl.id;
            return (
              <Card key={tpl.id} className="overflow-hidden flex flex-col">
                <div className="flex items-center justify-between gap-2 bg-pearl px-3.5 py-2 border-b border-borderSubtle">
                  <Badge variant="neutral">
                    {tpl.page_size_name} · {tpl.orientation}
                  </Badge>
                  {tpl.is_default && <Badge variant="blue">Default</Badge>}
                </div>
                <div className="h-48 bg-pearl border-b border-borderSubtle flex items-center justify-center p-3">
                  {thumbUrl ? (
                    <img
                      src={thumbUrl}
                      alt={`${tpl.name} letterhead preview`}
                      className="max-h-full max-w-full rounded border border-borderSubtle bg-white shadow-sm object-contain"
                    />
                  ) : (
                    <Layers className="h-10 w-10 text-slate-300" />
                  )}
                </div>

                <CardContent className="p-4 flex-1 flex flex-col justify-between space-y-4">
                  <div className="space-y-1.5">
                    {renamingId === tpl.id ? (
                      <div className="flex gap-1.5">
                        <Input
                          aria-label={`New name for ${tpl.name}`}
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Escape") setRenamingId(null);
                            if (e.key === "Enter") {
                              e.preventDefault();
                              void handleRename(tpl.id);
                            }
                          }}
                          className="h-8 text-xs"
                          autoFocus
                        />
                        <Button
                          size="sm"
                          disabled={isBusy}
                          onClick={() => void handleRename(tpl.id)}
                        >
                          Save
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={isBusy}
                          onClick={() => setRenamingId(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between gap-2">
                        <div className="font-semibold text-sm text-ink truncate">{tpl.name}</div>
                        <Button
                          size="icon"
                          variant="ghost"
                          className="h-7 w-7 shrink-0"
                          aria-label={`Rename ${tpl.name}`}
                          disabled={isBusy}
                          onClick={() => {
                            setRenamingId(tpl.id);
                            setRenameValue(tpl.name);
                          }}
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    )}
                    <div className="text-xs text-slateMuted font-mono">
                      {tpl.page_width.toFixed(0)} × {tpl.page_height.toFixed(0)} pt · Safe T/B{" "}
                      {Math.round(tpl.safe_area_json.top)}/{Math.round(tpl.safe_area_json.bottom)} pt
                    </div>
                    <div className="text-[11px] text-slateMuted">
                      Added {formatDateTime(tpl.created_at)}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5 pt-2 border-t border-borderSubtle">
                    <Button
                      size="sm"
                      variant="outline"
                      className="flex-1"
                      disabled={isBusy}
                      onClick={() => setEditingSafeZone(tpl)}
                    >
                      <ShieldCheck className="h-3.5 w-3.5 text-cobalt-600" />
                      Safe zones
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={`Duplicate ${tpl.name}`}
                      disabled={isBusy}
                      onClick={() => void handleDuplicate(tpl)}
                    >
                      {isBusy ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                    </Button>
                    {!tpl.is_default && (
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Set ${tpl.name} as default`}
                        disabled={isBusy}
                        onClick={() => void handleSetDefault(tpl)}
                      >
                        <Star className="h-3.5 w-3.5" />
                      </Button>
                    )}
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={`Delete ${tpl.name}`}
                      disabled={isBusy}
                      onClick={() => setConfirmDelete(tpl)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {editingSafeZone && (
        <SafeZoneModal
          template={editingSafeZone}
          onClose={() => setEditingSafeZone(null)}
          onSave={(safe) => handleSaveSafeZones(editingSafeZone.id, safe)}
        />
      )}

      <ConfirmDialog
        open={Boolean(confirmDelete)}
        title="Delete letterhead template?"
        description={
          confirmDelete
            ? `Permanently delete "${confirmDelete.name}" from workspace storage? Existing composed jobs keep their rendered outputs, but new compositions cannot select this template.`
            : ""
        }
        confirmLabel="Delete template"
        busy={Boolean(confirmDelete && busyId === confirmDelete.id)}
        onCancel={() => setConfirmDelete(null)}
        onConfirm={executeDelete}
      />
    </AppShell>
  );
}
