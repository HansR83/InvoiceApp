import { useTranslation } from "react-i18next";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";

export function AuthShell({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-muted p-4">
      <div className="text-2xl font-semibold">{t("app.name")}</div>
      <Card className="w-full max-w-sm">
        <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
        <CardContent>{children}</CardContent>
      </Card>
      <p className="max-w-sm text-center text-xs text-muted-foreground">{t("app.disclaimer")}</p>
    </div>
  );
}
