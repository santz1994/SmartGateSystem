import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { ToastProvider } from "@/components/ui";
import { Layout } from "@/components/Layout";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { CameraPage } from "@/pages/CameraPage";
import { CameraSettingsPage } from "@/pages/CameraSettingsPage";
import { UploadPage } from "@/pages/UploadPage";
import { LogsPage } from "@/pages/LogsPage";
import { LogDetailPage } from "@/pages/LogDetailPage";
import { VehiclesPage } from "@/pages/VehiclesPage";
import { BookingsPage } from "@/pages/BookingsPage";
import { TrainingPage } from "@/pages/TrainingPage";
import { AuditLogsPage } from "@/pages/AuditLogsPage";

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter basename="/app">
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />

              <Route
                element={
                  <ProtectedRoute>
                    <Layout />
                  </ProtectedRoute>
                }
              >
                <Route path="/" element={<DashboardPage />} />
                <Route
                  path="/camera"
                  element={
                    <ProtectedRoute roles={["admin", "satpam"]}>
                      <CameraPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/cameras/settings"
                  element={
                    <ProtectedRoute roles={["admin"]}>
                      <CameraSettingsPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/upload"
                  element={
                    <ProtectedRoute roles={["admin", "satpam"]}>
                      <UploadPage />
                    </ProtectedRoute>
                  }
                />
                <Route path="/logs" element={<LogsPage />} />
                <Route path="/logs/:id" element={<LogDetailPage />} />
                <Route
                  path="/vehicles"
                  element={
                    <ProtectedRoute roles={["admin", "satpam", "hrga"]}>
                      <VehiclesPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/bookings"
                  element={
                    <ProtectedRoute roles={["admin", "hrga", "satpam"]}>
                      <BookingsPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/training"
                  element={
                    <ProtectedRoute roles={["admin"]}>
                      <TrainingPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/audit-logs"
                  element={
                    <ProtectedRoute roles={["admin"]}>
                      <AuditLogsPage />
                    </ProtectedRoute>
                  }
                />
              </Route>

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AuthProvider>
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
