// The "legacy" build supports older browsers too (e.g. Safari before 17.4), which the modern build does not.
import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";
import workerUrl from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { FormError } from "@/components/ui/form";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

/**
 * Renders a PDF onto canvases in the page itself. Browsers' built-in PDF viewers do not
 * work reliably in frames (strict CSP, iOS Safari), so we draw the real PDF bytes ourselves.
 */
export function PdfViewer({ load, deps, title }: { load: () => Promise<ArrayBuffer>; deps: unknown[]; title: string }) {
  const { t } = useTranslation();
  const box = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    let cancelled = false;
    let doc: pdfjs.PDFDocumentProxy | null = null;
    setBusy(true);
    (async () => {
      try {
        const data = await load();
        if (cancelled) return;
        doc = await pdfjs.getDocument({ data, isEvalSupported: false, disableFontFace: true }).promise;
        const width = box.current?.clientWidth ?? 800;
        const canvases: HTMLCanvasElement[] = [];
        for (let n = 1; n <= doc.numPages; n++) {
          const page = await doc.getPage(n);
          const base = page.getViewport({ scale: 1 });
          const ratio = window.devicePixelRatio || 1;
          const viewport = page.getViewport({ scale: (width / base.width) * ratio });
          const canvas = document.createElement("canvas");
          canvas.width = viewport.width;
          canvas.height = viewport.height;
          canvas.style.width = "100%";
          canvas.className = "rounded-sm bg-white shadow";
          canvas.setAttribute("role", "img");
          canvas.setAttribute("aria-label", `${title} – ${t("common.pageOf", { page: n, pages: doc.numPages })}`);
          await page.render({ canvasContext: canvas.getContext("2d")!, viewport }).promise;
          if (cancelled) return;
          canvases.push(canvas);
        }
        if (cancelled || !box.current) return;
        box.current.replaceChildren(...canvases);
        setError(null);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : t("common.error"));
      } finally {
        if (!cancelled) setBusy(false);
      }
    })();
    return () => { cancelled = true; void doc?.destroy(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return (
    <section aria-label={title} aria-busy={busy} className="grid gap-2">
      <FormError message={error} />
      {busy && <p className="text-sm text-muted-foreground">{t("common.loading")}</p>}
      <div ref={box} data-testid="pdf-pages" className="grid gap-4 rounded-md border bg-muted p-2 sm:p-4" />
    </section>
  );
}
