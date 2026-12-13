import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthProvider";
import { RequireAuth, RequireRole } from "./auth/guards";
import { Layout } from "./components/Layout";
import "./i18n";
import "./index.css";
import { AuditLogPage } from "./pages/AuditLogPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { ForcedChangePasswordPage, ForgotPasswordPage, ResetPasswordPage } from "./pages/PasswordPages";
import { ProfilePage } from "./pages/ProfilePage";
import { UsersPage } from "./pages/UsersPage";
import { RelationDetailPage } from "./pages/relations/RelationDetailPage";
import { RelationFormPage } from "./pages/relations/RelationFormPage";
import { RelationsPage } from "./pages/relations/RelationsPage";
import { CompanySettingsPage } from "./pages/settings/CompanySettingsPage";
import { LedgerAccountsPage } from "./pages/settings/LedgerAccountsPage";
import { SettingsLayout } from "./pages/settings/SettingsLayout";
import { VatRatesPage } from "./pages/settings/VatRatesPage";
import { TemplatesPage } from "./pages/settings/TemplatesPage";
import { ItemsPage } from "./pages/items/ItemsPage";
import { InvoicesPage } from "./pages/invoices/InvoicesPage";
import { InvoiceDetailPage } from "./pages/invoices/InvoiceDetailPage";
import { InvoiceEditPage } from "./pages/invoices/InvoiceEditPage";
import { PurchasesPage } from "./pages/purchases/PurchasesPage";
import { PurchaseDetailPage } from "./pages/purchases/PurchaseDetailPage";
import { PurchaseEditPage } from "./pages/purchases/PurchaseEditPage";
import { BalancePage } from "./pages/accounting/BalancePage";
import { JournalPage } from "./pages/accounting/JournalPage";
import { ReportsPage } from "./pages/accounting/ReportsPage";
import { BookYearsPage } from "./pages/accounting/BookYearsPage";
import { VatReturnPage } from "./pages/accounting/VatReturnPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/inloggen" element={<LoginPage />} />
            <Route path="/wachtwoord-vergeten" element={<ForgotPasswordPage />} />
            <Route path="/wachtwoord-herstellen" element={<ResetPasswordPage />} />
            <Route element={<RequireAuth />}>
              <Route path="/wachtwoord-wijzigen" element={<ForcedChangePasswordPage />} />
              <Route element={<Layout />}>
                <Route index element={<DashboardPage />} />
                <Route path="/account" element={<ProfilePage />} />
                <Route path="/relaties" element={<RelationsPage />} />
                <Route path="/relaties/:id" element={<RelationDetailPage />} />
                <Route path="/artikelen" element={<ItemsPage />} />
                <Route path="/facturen" element={<InvoicesPage />} />
                <Route path="/facturen/:id" element={<InvoiceDetailPage />} />
                <Route path="/inkoop" element={<PurchasesPage />} />
                <Route path="/inkoop/:id" element={<PurchaseDetailPage />} />
                <Route path="/balans" element={<BalancePage />} />
                <Route path="/rapportages" element={<ReportsPage />} />
                <Route path="/journaal" element={<JournalPage />} />
                <Route path="/btw" element={<VatReturnPage />} />
                <Route path="/boekjaren" element={<BookYearsPage />} />
                <Route element={<RequireRole roles={["admin", "boekhouder", "medewerker"]} />}>
                  <Route path="/relaties/nieuw" element={<RelationFormPage />} />
                  <Route path="/relaties/:id/bewerken" element={<RelationFormPage />} />
                  <Route path="/facturen/nieuw" element={<InvoiceEditPage />} />
                  <Route path="/facturen/:id/bewerken" element={<InvoiceEditPage />} />
                </Route>
                <Route path="/instellingen" element={<SettingsLayout />}>
                  <Route index element={<CompanySettingsPage />} />
                  <Route path="btw" element={<VatRatesPage />} />
                  <Route path="grootboek" element={<LedgerAccountsPage />} />
                  <Route path="sjablonen" element={<TemplatesPage />} />
                </Route>
                <Route element={<RequireRole roles={["admin"]} />}>
                  <Route path="/gebruikers" element={<UsersPage />} />
                </Route>
                <Route element={<RequireRole roles={["admin", "boekhouder"]} />}>
                  <Route path="/auditlog" element={<AuditLogPage />} />
                  <Route path="/inkoop/nieuw" element={<PurchaseEditPage />} />
                  <Route path="/inkoop/:id/bewerken" element={<PurchaseEditPage />} />
                </Route>
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
