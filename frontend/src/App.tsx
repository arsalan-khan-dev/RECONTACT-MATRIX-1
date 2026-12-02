import { lazy, Suspense } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { NAVIGATION_ITEMS } from "./app/navigation";
import { LoadingSpinner } from "./components/ui/States";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { AuditLogsPage } from "./features/audit/AuditLogsPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { ModulePlaceholderPage } from "./features/placeholders/ModulePlaceholderPage";
import { TargetDetailPage } from "./features/targets/TargetDetailPage";
import { TargetsPage } from "./features/targets/TargetsPage";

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
        <Route path="/" element={<DashboardPage />} />
        <Route path="/targets" element={<TargetsPage />} />
        <Route path="/targets/:id" element={<TargetDetailPage />} />
        <Route path="/assessments" element={<Suspense fallback={<LoadingSpinner label="Loading assessments..." />}><AssessmentsPage /></Suspense>} />
        <Route path="/assessments/:id" element={<Suspense fallback={<LoadingSpinner label="Loading assessment..." />}><AssessmentDetailPage /></Suspense>} />
        <Route path="/findings" element={<Suspense fallback={<LoadingSpinner label="Loading findings..." />}><FindingsPage /></Suspense>} />
        <Route path="/findings/:id" element={<Suspense fallback={<LoadingSpinner label="Loading finding..." />}><FindingDetailPage /></Suspense>} />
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
