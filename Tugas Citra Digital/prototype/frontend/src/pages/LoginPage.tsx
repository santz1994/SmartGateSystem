import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Moon, ShieldCheck, Sun, User } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { ApiError } from "@/lib/api";
import { Button } from "@/components/ui";

export function LoginPage() {
  const { login, authenticated, role, appVersion } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authenticated && role) {
      navigate(role === "beacukai" ? "/logs" : "/", { replace: true });
    }
  }, [authenticated, role, navigate]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await login(username.trim(), password);
      navigate(res.default_route || "/", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Gagal menghubungi server autentikasi.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas px-4 py-8 text-ink">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6">
        <div className="mb-5 flex items-center justify-between border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-md border border-ok-border bg-ok-bg text-ok-fg">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </span>
            <div>
              <div className="text-sm font-bold tracking-tight text-ink">
                Smart Gate
              </div>
              <div className="text-[11px] text-muted">
                Sistem Log Kendaraan Terpadu
              </div>
            </div>
          </div>
          <Button
            variant="icon"
            size="sm"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Mode Terang" : "Mode Gelap"}
          >
            {theme === "dark" ? (
              <Sun className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Moon className="h-4 w-4" aria-hidden="true" />
            )}
          </Button>
        </div>

        <h1 className="text-base font-semibold text-ink">Masuk Operator</h1>
        <p className="mt-1 text-xs text-muted">
          Otorisasi aplikasi berbasis peran (LAN / Offline · WIB GMT+7).
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-md border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-fg"
          >
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3.5">
          <div>
            <label
              htmlFor="login-username"
              className="mb-1 block text-xs font-medium text-ink-secondary"
            >
              Username
            </label>
            <div className="relative">
              <User
                className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-muted"
                aria-hidden="true"
              />
              <input
                id="login-username"
                name="username"
                type="text"
                autoComplete="username"
                autoFocus
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-inset pr-3 pl-8 text-sm text-ink placeholder:text-muted focus:border-info focus:outline-none"
                placeholder="admin / satpam1 / hrga1 / beacukai1"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="mb-1 block text-xs font-medium text-ink-secondary"
            >
              Password
            </label>
            <div className="relative">
              <Lock
                className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-muted"
                aria-hidden="true"
              />
              <input
                id="login-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-inset pr-9 pl-8 text-sm text-ink placeholder:text-muted focus:border-info focus:outline-none"
                placeholder="Masukkan password"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={
                  showPassword ? "Sembunyikan password" : "Tampilkan password"
                }
                className="absolute top-1/2 right-2 -translate-y-1/2 cursor-pointer rounded p-1 text-muted hover:text-ink"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          <Button
            type="submit"
            variant="primary"
            size="md"
            loading={submitting}
            className="w-full"
          >
            Masuk
          </Button>
        </form>

        <p className="mt-5 border-t border-border pt-3 text-center text-[11px] text-muted">
          Smart Gate System · YOLOv11n ONNX + PaddleOCR
          {appVersion ? ` · v${appVersion}` : ""}
        </p>
      </div>
    </div>
  );
}
