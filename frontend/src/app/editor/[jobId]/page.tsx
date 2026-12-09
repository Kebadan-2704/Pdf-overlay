import { DocumentEditorRouteClient } from "@/components/editor/document-editor-route-client";

export function generateStaticParams() {
  return [{ jobId: "view" }];
}

export default function DocumentEditorPage() {
  return <DocumentEditorRouteClient />;
}
