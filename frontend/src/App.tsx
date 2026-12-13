import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { CapacitorBridge } from "./components/common/CapacitorBridge";
import { AuthProvider } from "./contexts/AuthContext";
import { AgentCashHandoverPage } from "./pages/AgentCashHandoverPage";
import { AgentMemberDetailPage } from "./pages/AgentMemberDetailPage";
import { AgentMembersPage } from "./pages/AgentMembersPage";
import { AgentRecordCollectionPage } from "./pages/AgentRecordCollectionPage";
import { CompanyAddMemberPage } from "./pages/CompanyAddMemberPage";
import { CompanyAgentsPage } from "./pages/CompanyAgentsPage";
import { CompanyAuctionsPage } from "./pages/CompanyAuctionsPage";
import { CompanyCreateSchemePage } from "./pages/CompanyCreateSchemePage";
import { CompanyDashboardPage } from "./pages/CompanyDashboardPage";
import { CompanyMemberDetailPage } from "./pages/CompanyMemberDetailPage";
import { CompanyMembersPage } from "./pages/CompanyMembersPage";
import { CompanyPaymentSubmissionsPage } from "./pages/CompanyPaymentSubmissionsPage";
import { CompanyReceiptsPage } from "./pages/CompanyReceiptsPage";
import { CompanyReconciliationPage } from "./pages/CompanyReconciliationPage";
import { CompanyRegisterPage } from "./pages/CompanyRegisterPage";
import { CompanyReportsPage } from "./pages/CompanyReportsPage";
import { CompanySettingsPage } from "./pages/CompanySettingsPage";
import { CompanySchemeDetailPage } from "./pages/CompanySchemeDetailPage";
import { CompanySchemesPage } from "./pages/CompanySchemesPage";
import { CompanySelectPage } from "./pages/CompanySelectPage";
import { CompanyStatusPage } from "./pages/CompanyStatusPage";
import { LoginPage } from "./pages/LoginPage";
import { MemberAuctionsPage } from "./pages/MemberAuctionsPage";
import { MemberDashboardPage } from "./pages/MemberDashboardPage";
import { MemberNotificationsPage } from "./pages/MemberNotificationsPage";
import { MemberPaymentOptionsPage } from "./pages/MemberPaymentOptionsPage";
import { MemberPaymentsPage } from "./pages/MemberPaymentsPage";
import { MemberProfilePage } from "./pages/MemberProfilePage";
import { MemberReceiptsPage } from "./pages/MemberReceiptsPage";
import { MemberSchemesPage } from "./pages/MemberSchemesPage";
import { MemberSubmitPaymentPage } from "./pages/MemberSubmitPaymentPage";
import { MemberSupportPage } from "./pages/MemberSupportPage";
import { OtpVerifyPage } from "./pages/OtpVerifyPage";
import { SuperAdminDashboardPage } from "./pages/SuperAdminDashboardPage";
import {
  RequireActiveAgent,
  RequireActiveCompanyAdmin,
  RequireActiveMember,
  RequireAuth,
  RequireSuperAdmin,
} from "./routes/ProtectedRoute";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <CapacitorBridge />
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/verify-otp" element={<OtpVerifyPage />} />

          <Route
            path="/register-company"
            element={
              <RequireAuth>
                <CompanyRegisterPage />
              </RequireAuth>
            }
          />
          <Route
            path="/company-status"
            element={
              <RequireAuth>
                <CompanyStatusPage />
              </RequireAuth>
            }
          />
          <Route
            path="/select-company"
            element={
              <RequireAuth>
                <CompanySelectPage />
              </RequireAuth>
            }
          />

          {/* Company Admin Workspace */}
          <Route
            path="/company/dashboard"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyDashboardPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/members"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyMembersPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/members/new"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyAddMemberPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/members/:memberId"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyMemberDetailPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/agents"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyAgentsPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/schemes"
            element={
              <RequireActiveCompanyAdmin>
                <CompanySchemesPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/schemes/new"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyCreateSchemePage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/schemes/:schemeId"
            element={
              <RequireActiveCompanyAdmin>
                <CompanySchemeDetailPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/auctions"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyAuctionsPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/settings"
            element={
              <RequireActiveCompanyAdmin>
                <CompanySettingsPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/payment-submissions"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyPaymentSubmissionsPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/receipts"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyReceiptsPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/reconciliation"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyReconciliationPage />
              </RequireActiveCompanyAdmin>
            }
          />
          <Route
            path="/company/reports"
            element={
              <RequireActiveCompanyAdmin>
                <CompanyReportsPage />
              </RequireActiveCompanyAdmin>
            }
          />

          {/* Collection Agent Portal */}
          <Route
            path="/agent/members"
            element={
              <RequireActiveAgent>
                <AgentMembersPage />
              </RequireActiveAgent>
            }
          />
          <Route
            path="/agent/collect"
            element={
              <RequireActiveAgent>
                <AgentRecordCollectionPage />
              </RequireActiveAgent>
            }
          />
          <Route
            path="/agent/handovers"
            element={
              <RequireActiveAgent>
                <AgentCashHandoverPage />
              </RequireActiveAgent>
            }
          />
          <Route
            path="/agent/members/:memberId"
            element={
              <RequireActiveAgent>
                <AgentMemberDetailPage />
              </RequireActiveAgent>
            }
          />

          {/* Member Portal */}
          <Route
            path="/member/dashboard"
            element={
              <RequireActiveMember>
                <MemberDashboardPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/profile"
            element={
              <RequireActiveMember>
                <MemberProfilePage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/schemes"
            element={
              <RequireActiveMember>
                <MemberSchemesPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/payment-options"
            element={
              <RequireActiveMember>
                <MemberPaymentOptionsPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/payments"
            element={
              <RequireActiveMember>
                <MemberPaymentsPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/payments/submit"
            element={
              <RequireActiveMember>
                <MemberSubmitPaymentPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/receipts"
            element={
              <RequireActiveMember>
                <MemberReceiptsPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/notifications"
            element={
              <RequireActiveMember>
                <MemberNotificationsPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/support"
            element={
              <RequireActiveMember>
                <MemberSupportPage />
              </RequireActiveMember>
            }
          />
          <Route
            path="/member/auctions"
            element={
              <RequireActiveMember>
                <MemberAuctionsPage />
              </RequireActiveMember>
            }
          />

          {/* Platform Super Admin Console */}
          <Route
            path="/admin/organisations"
            element={
              <RequireSuperAdmin>
                <SuperAdminDashboardPage />
              </RequireSuperAdmin>
            }
          />

          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
