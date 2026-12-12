import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function DashboardPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">{t("nav.dashboard")}</h1>
      <Card>
        <CardHeader><CardTitle>{t("dashboard.welcome", { name: user?.full_name || user?.email })}</CardTitle></CardHeader>
        <CardContent className="text-sm text-muted-foreground">{t("dashboard.phaseNote")}</CardContent>
      </Card>
    </div>
  );
}
