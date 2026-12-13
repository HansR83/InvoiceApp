import { FileDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { download } from "@/lib/api";
import { Button } from "./ui/button";
import { FormError } from "./ui/form";

/** CSV and PDF buttons for a report endpoint that accepts ?format=csv|pdf. */
export function ExportButtons({ path, name, pdf = true, csv = true }: { path: string; name: string; pdf?: boolean; csv?: boolean }) {
  const { t } = useTranslation();
  const [error, setError] = useState<string | null>(null);
  const sep = path.includes("?") ? "&" : "?";
  const go = (fmt: "csv" | "pdf") => {
    setError(null);
    download(`${path}${sep}format=${fmt}`, `${name}.${fmt}`).catch((e) => setError(e.message));
  };
  return (
    <div className="grid justify-items-end gap-2">
      <div className="flex gap-2">
        {csv && <Button variant="outline" size="sm" onClick={() => go("csv")}><FileDown /> {t("exports.csv")}</Button>}
        {pdf && <Button variant="outline" size="sm" onClick={() => go("pdf")}><FileDown /> {t("exports.pdf")}</Button>}
      </div>
      <FormError message={error} />
    </div>
  );
}
