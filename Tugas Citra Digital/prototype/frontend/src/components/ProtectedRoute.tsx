import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import type { UserRole } from "@/types/api";
import { Button } from "@/components/ui";

export interface ProtectedRouteProps {
  roles?: UserRole[];
  children: ReactNode;
}

export function ProtectedRoute({ roles, children }: ProtectedRouteProps) {
  const { authenticated, loading, role } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center p-6 text-sm text-muted">
        Memverifikasi sesi operator...
      </div>
    );
  }

  if (!authenticated || !role) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (roles && roles.length > 0 && !roles.includes(role)) {
    const fallback = role === "beacukai" ? "/logs" : "/";
    return (
      <div className="mx-auto my-12 max-w-md rounded-lg border border-danger-border bg-surface p-6 text-center">
        <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full border border-danger-border bg-danger-bg text-danger-fg">
          <ShieldAlert className="h-5 w-5" aria-hidden="true" />
        </div>
        <h1 className="text-base font-semibold text-ink">Akses Ditolak (403)</h1>
        <p className="mt-1.5 text-sm text-muted">
          Peran Anda tidak memiliki izin untuk membuka halaman ini.
        </p>
        <div className="mt-4 flex justify-center">
          <Button variant="primary" size="sm" onClick={() => window.location.assign(`/app${fallback}`)}>
            Kembali ke Halaman Utama
          </Button>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
