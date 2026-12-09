export const isDesktopStaticMode =
  process.env.NEXT_PUBLIC_DESKTOP_EXPORT === "1";

export function getEditorHref(jobId: string): string {
  const safeId = encodeURIComponent(jobId);
  if (isDesktopStaticMode) {
    return `/editor?jobId=${safeId}`;
  }
  return `/editor/${safeId}`;
}
