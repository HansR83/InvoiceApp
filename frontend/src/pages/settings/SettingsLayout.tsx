import { useTranslation } from "react-i18next";
import { Outlet } from "react-router-dom";
import { TabLinks } from "@/components/ui/tabs";

export function SettingsLayout() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">{t("settings.title")}</h1>
      <TabLinks tabs={[
        { to: "/instellingen", label: t("settings.company"), end: true },
        { to: "/instellingen/btw", label: t("settings.vat") },
        { to: "/instellingen/grootboek", label: t("settings.ledger") },
        { to: "/instellingen/sjablonen", label: t("settings.templates") },
      ]} />
      <Outlet />
    </div>
  );
}
