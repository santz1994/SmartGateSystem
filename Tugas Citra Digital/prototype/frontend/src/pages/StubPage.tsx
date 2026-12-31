import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Moon, Sun, User } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { ApiError } from "@/lib/api";
import { Badge, Button, PlateChip } from "@/components/ui";

export function StubPage({
  title,
  route,
  description,
}: {
  title: string;
  route: string;
  description: string;
}) {
  return (
    <section className="rounded-lg border border-border bg-surface p-6">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <div>
          <h1 className="text-lg font-semibold text-ink">{title}</h1>
          <p className="mt-0.5 text-sm text-muted">{description}</p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone="info">Phase 2 Shell</Badge>
          <PlateChip plate={route} />
        </div>
      </div>
      <p className="mt-4 text-sm text-ink-secondary">
        Halaman operasional lengkap akan dimigrasikan pada Phase 3 dengan paritas penuh terhadap API Flask.
      </p>
    </section>
  );
}

export function LoginStubPage() {
  const { login, authenticated, role } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (authenticated && role) {
    navigate(role === "beacukai" ? "/logs" : "/", { replace: true });
  }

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
        <div className="mb-5 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full bg-ok" aria-hidden="true" />
            <span className="text-base font-bold tracking-tight">Smart Gate</span>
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

        <h1 className="text-lg font-semibold text-ink">Masuk Operator</h1>
        <p className="mt-1 text-xs text-muted">
          Otorisasi aplikasi Smart Gate System (LAN / Offline).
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
                placeholder="••••••••"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Sembunyikan password" : "Tampilkan password"}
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
      </div>
    </div>
  );
}
