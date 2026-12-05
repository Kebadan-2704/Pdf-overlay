import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ptToMm(pt: number): string {
  return `${(pt * 0.352778).toFixed(1)} mm`;
}

export function round1(val: number): number {
  if (!Number.isFinite(val)) return 0;
  return Math.round(val * 10) / 10;
}

export function pluralize(count: number, singular: string, plural?: string): string {
  return `${count} ${count === 1 ? singular : plural ?? `${singular}s`}`;
}

const ISSUE_CODE_LABELS: Record<string, string> = {
  OUTSIDE_PAGE_BOUNDARIES: "Outside page bounds",
  HEADER_COLLISION: "Header overlap",
  FOOTER_COLLISION: "Footer overlap",
  PROTECTED_ZONE_OVERLAP: "Protected zone overlap",
  PROTECTED_ZONE_COLLISION: "Protected zone overlap",
  BLANK_PAGE: "Blank page",
  UNUSUAL_SCALING: "Extreme scaling",
  MICROSCOPIC_TEXT: "Tiny text",
  POTENTIALLY_UNREADABLE_TEXT: "Small font readability",
  UNEMBEDDED_FONTS: "Unembedded fonts",
  LOW_CONTENT_DPI: "Low image resolution",
};

export function formatIssueCode(code: string): string {
  return ISSUE_CODE_LABELS[code] ?? code.replace(/_/g, " ").toLowerCase();
}
