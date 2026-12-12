import { Component, lazy, Suspense } from "react";
import type { ComponentProps, ReactNode } from "react";
import type { PdfViewer as Viewer } from "./PdfViewer";

const Inner = lazy(() => import("./PdfViewer").then((m) => ({ default: m.PdfViewer })));

/** A failing preview must never take the rest of the page (for example the template form) down with it. */
class PreviewBoundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) {
    return { error: e instanceof Error ? e.message : String(e) };
  }
  render() {
    if (this.state.error) {
      return (
        <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          Het voorbeeld kan in deze browser niet worden getoond ({this.state.error}). Gebruik "PDF downloaden".
        </div>
      );
    }
    return this.props.children;
  }
}

/** pdf.js is large, so it is only downloaded when a preview is actually opened. */
export function PdfViewer(props: ComponentProps<typeof Viewer>) {
  return (
    <PreviewBoundary>
      <Suspense fallback={<p className="text-sm text-muted-foreground">Laden…</p>}><Inner {...props} /></Suspense>
    </PreviewBoundary>
  );
}
