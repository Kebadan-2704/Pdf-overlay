"use client";

import { useParams } from "next/navigation";
import { DocumentEditorView } from "@/components/editor/document-editor-view";

export function DocumentEditorRouteClient() {
  const params = useParams<{ jobId: string }>();
  const raw = params?.jobId ?? "";
  let resolvedJobId = raw;
  if (typeof window !== "undefined" && (!resolvedJobId || resolvedJobId === "view")) {
    const fromQuery = new URLSearchParams(window.location.search).get("jobId");
    if (fromQuery) {
      resolvedJobId = fromQuery;
    } else {
      const seg = window.location.pathname.split("/").filter(Boolean).pop();
      if (seg && seg !== "editor" && seg !== "view") {
        resolvedJobId = decodeURIComponent(seg);
      }
    }
  }
  return <DocumentEditorView jobId={resolvedJobId} />;
}
