import { lazy, Suspense } from "react";
import type { ComponentProps } from "react";
import type { PdfViewer as Viewer } from "./PdfViewer";

const Inner = lazy(() => import("./PdfViewer").then((m) => ({ default: m.PdfViewer })));

/** pdf.js is large, so it is only downloaded when a preview is actually opened. */
export function PdfViewer(props: ComponentProps<typeof Viewer>) {
  return <Suspense fallback={<p className="text-sm text-muted-foreground">Laden…</p>}><Inner {...props} /></Suspense>;
}
