"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { ApiError, resolveBackendUrl } from "@/lib/api";
import { round1 } from "@/lib/utils";
import type { LetterheadTemplate, ProtectedZone, SafeAreaConfig } from "@/types/api";

export function SafeZoneModal({
  template,
  onClose,
  onSave,
}: {
  template: LetterheadTemplate;
  onClose: () => void;
  onSave: (safeArea: SafeAreaConfig) => Promise<void>;
}) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const pw = template.page_width || 595.28;
  const ph = template.page_height || 841.89;

  const [safeArea, setSafeArea] = useState<SafeAreaConfig>(() => ({
    top: round1(template.safe_area_json.top ?? 116),
    bottom: round1(template.safe_area_json.bottom ?? 112),
    left: round1(template.safe_area_json.left ?? 42),
    right: round1(template.safe_area_json.right ?? 42),
    header_height: round1(template.safe_area_json.header_height ?? 112),
    footer_height: round1(template.safe_area_json.footer_height ?? 108),
    protected_zones: (template.safe_area_json.protected_zones ?? []).map((z) => ({
      ...z,
      x: round1(z.x),
      y: round1(z.y),
      width: round1(z.width),
      height: round1(z.height),
    })),
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const prevFocus = document.activeElement as HTMLElement | null;
    const firstInput = dialogRef.current?.querySelector<HTMLElement>("button, input");
    firstInput?.focus();

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !saving) {
        onClose();
        return;
      }
      if (e.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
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

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      prevFocus?.focus?.();
    };
  }, [saving, onClose]);

  const thumbUrl = resolveBackendUrl(template.preview_url);

  function clamp(val: number, min: number, max: number): number {
    if (!Number.isFinite(val)) return min;
    return round1(Math.min(max, Math.max(min, val)));
  }

  function updateField(
    key: keyof Omit<SafeAreaConfig, "protected_zones">,
    raw: number,
    maxVal: number
  ) {
    setSafeArea((prev) => ({
      ...prev,
      [key]: clamp(raw, 0, maxVal),
    }));
  }

  function updateZone(idx: number, patch: Partial<ProtectedZone>) {
    setSafeArea((prev) => {
      const next = [...prev.protected_zones];
      const cur = next[idx];
      if (!cur) return prev;
      next[idx] = {
        ...cur,
        ...patch,
        x: patch.x !== undefined ? clamp(patch.x, 0, pw) : cur.x,
        y: patch.y !== undefined ? clamp(patch.y, 0, ph) : cur.y,
        width: patch.width !== undefined ? clamp(patch.width, 4, pw) : cur.width,
        height: patch.height !== undefined ? clamp(patch.height, 4, ph) : cur.height,
      };
      return { ...prev, protected_zones: next };
    });
  }

  function addProtectedZone() {
    const newZone: ProtectedZone = {
      label: `Protected Zone ${safeArea.protected_zones.length + 1}`,
      x: 40,
      y: 40,
      width: 180,
      height: 60,
    };
    setSafeArea((prev) => ({
      ...prev,
      protected_zones: [...prev.protected_zones, newZone],
    }));
  }

  function removeZone(idx: number) {
    setSafeArea((prev) => ({
      ...prev,
      protected_zones: prev.protected_zones.filter((_, i) => i !== idx),
    }));
  }

  async function handleSubmit() {
    if (safeArea.top + safeArea.bottom >= ph - 40) {
      setError("Top and bottom margins leave less than 40 pt of printable vertical space.");
      return;
    }
    if (safeArea.left + safeArea.right >= pw - 40) {
      setError("Left and right margins leave less than 40 pt of printable horizontal space.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSave(safeArea);
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not save safe-zone settings."
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-3 sm:p-4 backdrop-blur-[1px]"
      onClick={() => {
        if (!saving) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-4xl max-h-[90vh] flex flex-col rounded-2xl border border-borderSubtle bg-surface shadow-sheet overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="shrink-0 flex items-center justify-between gap-2 border-b border-borderSubtle px-5 py-3.5">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base sm:text-lg font-semibold text-ink truncate">
              Configure Safe Zones — {template.name}
            </h2>
            <p className="text-xs text-slateMuted font-mono">
              {template.page_size_name} ({pw.toFixed(1)} × {ph.toFixed(1)} pt ·{" "}
              {template.orientation})
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Close safe zone modal"
            disabled={saving}
            onClick={onClose}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto grid grid-cols-1 gap-6 p-5 sm:p-6 md:grid-cols-2">
          {/* Live Visual Safe-Zone Inspector */}
          <div className="flex items-center justify-center rounded-xl border border-borderSubtle bg-pearl p-4">
            <div
              className="relative w-full max-w-[320px] bg-white shadow-card border border-borderSubtle overflow-hidden"
              style={{ aspectRatio: `${pw} / ${ph}` }}
            >
              {thumbUrl && (
                <img
                  src={thumbUrl}
                  alt={`${template.name} safe-zone preview`}
                  className="h-full w-full object-contain"
                />
              )}

              {/* Header protection band */}
              <div
                className="absolute left-0 right-0 top-0 bg-amber-500/20 border-b border-dashed border-amber-600"
                style={{ height: `${Math.min(100, (safeArea.header_height / ph) * 100)}%` }}
              />
              {/* Footer protection band */}
              <div
                className="absolute left-0 right-0 bottom-0 bg-amber-500/20 border-t border-dashed border-amber-600"
                style={{ height: `${Math.min(100, (safeArea.footer_height / ph) * 100)}%` }}
              />
              {/* Safe printable region */}
              <div
                className="absolute border-2 border-cobalt-600 bg-cobalt-500/5"
                style={{
                  top: `${Math.min(90, (safeArea.top / ph) * 100)}%`,
                  bottom: `${Math.min(90, (safeArea.bottom / ph) * 100)}%`,
                  left: `${Math.min(90, (safeArea.left / pw) * 100)}%`,
                  right: `${Math.min(90, (safeArea.right / pw) * 100)}%`,
                }}
              />
              {/* Custom protected regions */}
              {safeArea.protected_zones
                .filter((z) => z.label !== "Header Region" && z.label !== "Footer Region")
                .map((z, idx) => (
                  <div
                    key={`${z.label}-${idx}`}
                    className="absolute border border-red-500 bg-red-500/15"
                    style={{
                      left: `${(z.x / pw) * 100}%`,
                      top: `${(z.y / ph) * 100}%`,
                      width: `${Math.min(100, (z.width / pw) * 100)}%`,
                      height: `${Math.min(100, (z.height / ph) * 100)}%`,
                    }}
                    title={z.label}
                  />
                ))}
            </div>
          </div>

          {/* Numeric Safe Zone & Margin Controls */}
          <div className="space-y-4">
            {error && (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
              >
                {error}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="sz-top">Top safe margin (pt)</Label>
                <Input
                  id="sz-top"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(ph - 40)}
                  value={safeArea.top}
                  onChange={(e) => updateField("top", Number(e.target.value), ph - 40)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sz-bottom">Bottom safe margin (pt)</Label>
                <Input
                  id="sz-bottom"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(ph - 40)}
                  value={safeArea.bottom}
                  onChange={(e) => updateField("bottom", Number(e.target.value), ph - 40)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sz-left">Left margin (pt)</Label>
                <Input
                  id="sz-left"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(pw - 40)}
                  value={safeArea.left}
                  onChange={(e) => updateField("left", Number(e.target.value), pw - 40)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sz-right">Right margin (pt)</Label>
                <Input
                  id="sz-right"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(pw - 40)}
                  value={safeArea.right}
                  onChange={(e) => updateField("right", Number(e.target.value), pw - 40)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sz-header">Protected header height (pt)</Label>
                <Input
                  id="sz-header"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(ph / 2)}
                  value={safeArea.header_height}
                  onChange={(e) => updateField("header_height", Number(e.target.value), ph / 2)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sz-footer">Protected footer height (pt)</Label>
                <Input
                  id="sz-footer"
                  type="number"
                  step="any"
                  min={0}
                  max={round1(ph / 2)}
                  value={safeArea.footer_height}
                  onChange={(e) => updateField("footer_height", Number(e.target.value), ph / 2)}
                />
              </div>
            </div>

            <div className="border-t border-borderSubtle pt-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slateMuted">Protected regions (pt)</span>
                <Button size="sm" variant="outline" onClick={addProtectedZone}>
                  <Plus className="h-3.5 w-3.5" />
                  Add region
                </Button>
              </div>
              <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
                {safeArea.protected_zones.map((z, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-borderSubtle bg-pearl p-2.5 text-xs space-y-2"
                  >
                    <div className="flex items-center gap-2">
                      <Input
                        aria-label={`Protected zone ${idx + 1} label`}
                        className="h-8 text-xs flex-1"
                        value={z.label}
                        onChange={(e) => updateZone(idx, { label: e.target.value })}
                      />
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Remove ${z.label || `protected zone ${idx + 1}`}`}
                        onClick={() => removeZone(idx)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-slateMuted" />
                      </Button>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5">
                      <div>
                        <Label htmlFor={`zone-${idx}-x`} className="text-[10px]">
                          X
                        </Label>
                        <Input
                          id={`zone-${idx}-x`}
                          type="number"
                          step="any"
                          min={0}
                          max={round1(pw)}
                          aria-label={`${z.label} X position in points`}
                          className="h-7 px-2 text-xs font-mono"
                          value={z.x}
                          onChange={(e) => updateZone(idx, { x: Number(e.target.value) })}
                        />
                      </div>
                      <div>
                        <Label htmlFor={`zone-${idx}-y`} className="text-[10px]">
                          Y
                        </Label>
                        <Input
                          id={`zone-${idx}-y`}
                          type="number"
                          step="any"
                          min={0}
                          max={round1(ph)}
                          aria-label={`${z.label} Y position in points`}
                          className="h-7 px-2 text-xs font-mono"
                          value={z.y}
                          onChange={(e) => updateZone(idx, { y: Number(e.target.value) })}
                        />
                      </div>
                      <div>
                        <Label htmlFor={`zone-${idx}-w`} className="text-[10px]">
                          Width
                        </Label>
                        <Input
                          id={`zone-${idx}-w`}
                          type="number"
                          step="any"
                          min={4}
                          max={round1(pw)}
                          aria-label={`${z.label} width in points`}
                          className="h-7 px-2 text-xs font-mono"
                          value={z.width}
                          onChange={(e) => updateZone(idx, { width: Number(e.target.value) })}
                        />
                      </div>
                      <div>
                        <Label htmlFor={`zone-${idx}-h`} className="text-[10px]">
                          Height
                        </Label>
                        <Input
                          id={`zone-${idx}-h`}
                          type="number"
                          step="any"
                          min={4}
                          max={round1(ph)}
                          aria-label={`${z.label} height in points`}
                          className="h-7 px-2 text-xs font-mono"
                          value={z.height}
                          onChange={(e) => updateZone(idx, { height: Number(e.target.value) })}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="shrink-0 flex items-center justify-end gap-2.5 border-t border-borderSubtle bg-surface px-6 py-3.5">
          <Button variant="outline" disabled={saving} onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => void handleSubmit()} disabled={saving}>
            {saving ? "Saving…" : "Save safe zones"}
          </Button>
        </div>
      </div>
    </div>
  );
}
