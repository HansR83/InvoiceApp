import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { PdfViewer } from "@/components/LazyPdfViewer";
import { fetchBytes } from "@/lib/api";

/** Shows the original supplier invoice: a freshly chosen file, or the stored attachment. */
export function DocumentPreview({ file, invoiceId, mime, version }: { file: File | null; invoiceId?: number; mime?: string | null; version?: unknown }) {
  const { t } = useTranslation();
  const [dataUrl, setDataUrl] = useState<string | null>(null);
  const isPdf = file ? file.type === "application/pdf" : mime === "application/pdf";

  // Images are read into data: URLs (the CSP allows data: images, not blob: URLs).
  useEffect(() => {
    setDataUrl(null);
    if (!file || isPdf) return;
    const r = new FileReader();
    r.onload = () => setDataUrl(String(r.result));
    r.readAsDataURL(file);
  }, [file, isPdf]);

  if (!file && !(invoiceId && mime)) {
    return <div className="grid min-h-64 place-items-center rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground">{t("purchases.dropHere")}</div>;
  }
  if (isPdf) {
    return <PdfViewer title={t("purchases.document")}
      load={() => (file ? file.arrayBuffer() : fetchBytes(`/purchase-invoices/${invoiceId}/document`))}
      deps={[file, invoiceId, version]} />;
  }
  const src = file ? dataUrl : `/api/purchase-invoices/${invoiceId}/document?v=${encodeURIComponent(String(version ?? ""))}`;
  return src ? <img src={src} alt={t("purchases.document")} className="w-full rounded-md border bg-white" /> : <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
}
