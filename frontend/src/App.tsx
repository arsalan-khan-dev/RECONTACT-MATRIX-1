import { lazy, Suspense } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { NAVIGATION_ITEMS } from "./app/navigation";
import { LoadingSpinner } from "./components/ui/States";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { AuditLogsPage } from "./features/audit/AuditLogsPage";
import { ModulePlaceholderPage } from "./features/placeholders/ModulePlaceholderPage";
import { TargetDetailPage } from "./features/targets/TargetDetailPage";
import { TargetsPage } from "./features/targets/TargetsPage";
import {
  ReconnaissancePage,
  AssetsPage,
  WebAssessmentPage,
  ApiAssessmentPage,
} from "./features/surface/SurfacePages";
import { SettingsPage } from "./features/settings/SettingsPage";

const DashboardPage = lazy(() =>
  import("./features/dashboard/DashboardPage").then((module) => ({
    default: module.DashboardPage,
  })),
);
const AssessmentsPage = lazy(() =>
  import("./features/assessments/AssessmentPages").then((module) => ({
    default: module.AssessmentsPage,
  })),
);
const AssessmentDetailPage = lazy(() =>
  import("./features/assessments/AssessmentPages").then((module) => ({
    default: module.AssessmentDetailPage,
  })),
);
const FindingsPage = lazy(() =>
  import("./features/findings/FindingPages").then((module) => ({
    default: module.FindingsPage,
  })),
);
const FindingDetailPage = lazy(() =>
  import("./features/findings/FindingPages").then((module) => ({
    default: module.FindingDetailPage,
  })),
);
const SecurityIntelligencePage = lazy(() =>
  import("./features/intelligence/SecurityIntelligencePages").then((module) => ({
    default: module.SecurityIntelligencePage,
  })),
);
const FindingReviewQueuePage = lazy(() =>
  import("./features/intelligence/SecurityIntelligencePages").then((module) => ({
    default: module.FindingReviewQueuePage,
  })),
);
const AssessmentHistoryPage = lazy(() =>
  import("./features/history/AssessmentHistoryPages").then((module) => ({ default: module.AssessmentHistoryPage })),
);
const AssessmentHistoryDetailPage = lazy(() =>
  import("./features/history/AssessmentHistoryPages").then((module) => ({ default: module.AssessmentHistoryDetailPage })),
);
const AssessmentComparisonPage = lazy(() =>
  import("./features/comparison/AssessmentComparisonPage").then((module) => ({ default: module.AssessmentComparisonPage })),
);
const AssessmentRunsPage = lazy(() =>
  import("./features/runs/AssessmentRunPages").then((module) => ({ default: module.AssessmentRunsPage })),
);
const AssessmentRunDetailPage = lazy(() =>
  import("./features/runs/AssessmentRunPages").then((module) => ({ default: module.AssessmentRunDetailPage })),
);
const ReportsPage = lazy(() =>
  import("./features/reports/ReportsPages").then((module) => ({ default: module.ReportsPage })),
);
const ReportDetailPage = lazy(() =>
  import("./features/reports/ReportsPages").then((module) => ({ default: module.ReportDetailPage })),
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoutes() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-canvas">
        <LoadingSpinner label="Verifying operator session..." />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Suspense fallback={<LoadingSpinner label="Loading dashboard..." />}><DashboardPage /></Suspense>} />
        <Route path="/targets" element={<TargetsPage />} />
        <Route path="/targets/:id" element={<TargetDetailPage />} />
        <Route path="/assessments" element={<Suspense fallback={<LoadingSpinner label="Loading assessments..." />}><AssessmentsPage /></Suspense>} />
        <Route path="/assessments/:id" element={<Suspense fallback={<LoadingSpinner label="Loading assessment..." />}><AssessmentDetailPage /></Suspense>} />
        <Route path="/runs" element={<Suspense fallback={<LoadingSpinner label="Loading assessment runs..." />}><AssessmentRunsPage /></Suspense>} />
        <Route path="/runs/:runId" element={<Suspense fallback={<LoadingSpinner label="Loading assessment run..." />}><AssessmentRunDetailPage /></Suspense>} />
        <Route path="/findings" element={<Suspense fallback={<LoadingSpinner label="Loading findings..." />}><FindingsPage /></Suspense>} />
        <Route path="/findings/:id" element={<Suspense fallback={<LoadingSpinner label="Loading finding..." />}><FindingDetailPage /></Suspense>} />
        <Route path="/intelligence" element={<Suspense fallback={<LoadingSpinner label="Loading security intelligence..." />}><SecurityIntelligencePage /></Suspense>} />
        <Route path="/reviews" element={<Suspense fallback={<LoadingSpinner label="Loading finding reviews..." />}><FindingReviewQueuePage /></Suspense>} />
        <Route path="/assessment-history" element={<Suspense fallback={<LoadingSpinner label="Loading assessment history..." />}><AssessmentHistoryPage /></Suspense>} />
        <Route path="/assessment-history/:id" element={<Suspense fallback={<LoadingSpinner label="Loading assessment history..." />}><AssessmentHistoryDetailPage /></Suspense>} />
        <Route path="/assessments/compare" element={<Suspense fallback={<LoadingSpinner label="Loading comparison..." />}><AssessmentComparisonPage /></Suspense>} />
        <Route path="/reports" element={<Suspense fallback={<LoadingSpinner label="Loading reports..." />}><ReportsPage /></Suspense>} />
        <Route path="/reports/:id" element={<Suspense fallback={<LoadingSpinner label="Loading report..." />}><ReportDetailPage /></Suspense>} />
        <Route path="/reconnaissance" element={<ReconnaissancePage />} />
        <Route path="/assets" element={<AssetsPage />} />
        <Route path="/web-assessment" element={<WebAssessmentPage />} />
        <Route path="/api-assessment" element={<ApiAssessmentPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/audit-logs" element={<AuditLogsPage />} />
        {NAVIGATION_ITEMS.filter((item) => !item.implemented).map((item) => (
          <Route
            key={item.path}
            path={item.path}
            element={<ModulePlaceholderPage module={item} />}
          />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/*" element={<ProtectedRoutes />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
