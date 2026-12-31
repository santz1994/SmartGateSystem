import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { api, setCsrfToken, setUnauthorizedHandler } from "@/lib/api";
import type { AuthState, LoginResponse, LogoutResponse, UserRole } from "@/types/api";

interface AuthContextValue {
  authenticated: boolean;
  loading: boolean;
  user: string | null;
  role: UserRole | null;
  roleLabel: string;
  showStickerUi: boolean;
  appVersion: string;
  login: (username: string, password: string) => Promise<LoginResponse>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const INITIAL_STATE: AuthState = {
  authenticated: false,
  username: null,
  role: null,
  role_label: "",
  csrf_token: "",
  show_sticker_ui: false,
  app_version: "",
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [state, setState] = useState<AuthState>(INITIAL_STATE);
  const [loading, setLoading] = useState(true);

  const applyAuthState = useCallback((data: AuthState) => {
    setCsrfToken(data.csrf_token);
    setState(data);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const data = await api.get<AuthState>("/api/auth/me", {
        skipAuthRedirect: true,
      });
      applyAuthState(data);
    } catch {
      setState(INITIAL_STATE);
    } finally {
      setLoading(false);
    }
  }, [applyAuthState]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setState((prev) => ({
        ...prev,
        authenticated: false,
        username: null,
        role: null,
        role_label: "",
      }));
      navigate("/login", { replace: true });
    });
    return () => setUnauthorizedHandler(null);
  }, [navigate]);

  const login = useCallback(
    async (username: string, password: string): Promise<LoginResponse> => {
      const data = await api.post<LoginResponse>(
        "/api/auth/login",
        { username, password },
        { skipAuthRedirect: true },
      );
      applyAuthState(data);
      return data;
    },
    [applyAuthState],
  );

  const logout = useCallback(async () => {
    try {
      const data = await api.post<LogoutResponse>("/api/auth/logout", undefined, {
        skipAuthRedirect: true,
      });
      applyAuthState(data);
    } finally {
      navigate("/login", { replace: true });
    }
  }, [applyAuthState, navigate]);

  const value = useMemo<AuthContextValue>(
    () => ({
      authenticated: state.authenticated,
      loading,
      user: state.username,
      role: state.role,
      roleLabel: state.role_label,
      showStickerUi: state.show_sticker_ui,
      appVersion: state.app_version,
      login,
      logout,
      refresh,
    }),
    [state, loading, login, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth harus dipakai di dalam AuthProvider");
  }
  return ctx;
}
