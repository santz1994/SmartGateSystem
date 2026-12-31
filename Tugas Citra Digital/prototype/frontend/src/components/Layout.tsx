import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  CalendarClock,
  Camera,
  Car,
  ChevronDown,
  ClipboardList,
  Cpu,
  FileSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings2,
  Sun,
  Upload,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { Button, RoleBadge } from "@/components/ui";
import type { UserRole } from "@/types/api";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles: UserRole[];
  end?: boolean;
}

const PRIMARY_NAV: NavItem[] = [
  {
    to: "/",
    label: "Dashboard",
    icon: LayoutDashboard,
    roles: ["admin", "satpam", "hrga", "beacukai"],
    end: true,
  },
  {
    to: "/upload",
    label: "Foto Manual",
    icon: Upload,
    roles: ["admin", "satpam"],
  },
  {
    to: "/camera",
    label: "Kamera",
    icon: Camera,
    roles: ["admin", "satpam"],
  },
  {
    to: "/vehicles",
    label: "Kendaraan",
    icon: Car,
    roles: ["admin", "satpam", "hrga"],
  },
  {
    to: "/bookings",
    label: "Jadwal / Izin",
    icon: CalendarClock,
    roles: ["admin", "hrga", "satpam"],
  },
  {
    to: "/logs",
    label: "Log Kendaraan",
    icon: ClipboardList,
    roles: ["admin", "satpam", "hrga", "beacukai"],
  },
];

const SYSTEM_NAV = [
  { to: "/cameras/settings", label: "Pengaturan Kamera", icon: Settings2 },
  { to: "/audit-logs", label: "Audit Operator", icon: FileSearch },
  { to: "/training", label: "Training", icon: Cpu },
];

export function Layout() {
  const { user, role, logout, appVersion } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [systemMenuOpen, setSystemMenuOpen] = useState(false);
  const systemMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setMobileOpen(false);
    setSystemMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (systemMenuRef.current && !systemMenuRef.current.contains(e.target as Node)) {
        setSystemMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const visibleNav = role
    ? PRIMARY_NAV.filter((item) => item.roles.includes(role)).map((item) =>
        item.to === "/logs" && role === "beacukai"
          ? { ...item, label: "Log Bea Cukai" }
          : item,
      )
    : [];

  const isSystemActive = SYSTEM_NAV.some((item) =>
    location.pathname.startsWith(item.to),
  );

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
      isActive
        ? "bg-primary text-primary-fg"
        : "text-ink-secondary hover:bg-elevated hover:text-ink"
    }`;

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      <a className="skip-link" href="#main-content">
        Lewati ke konten utama
      </a>

      {/* Slim Sticky Topbar (52px) */}
      <header className="sticky top-0 z-40 border-b border-border bg-surface">
        <div className="mx-auto flex h-[52px] max-w-[1600px] items-center justify-between gap-3 px-4">
          <div className="flex items-center gap-3">
            <NavLink
              to={role === "beacukai" ? "/logs" : "/"}
              className="flex items-center gap-2 text-ink no-underline"
            >
              <span
                className="h-2.5 w-2.5 rounded-full bg-ok"
                aria-hidden="true"
              />
              <span className="text-sm font-bold tracking-tight whitespace-nowrap">
                Smart Gate
              </span>
              <span className="hidden text-xs text-muted xl:inline">
                Sistem Log Kendaraan Terpadu
              </span>
            </NavLink>

            {role && (
              <nav
                aria-label="Navigasi Utama"
                className="topbar-desktop-nav ml-2 items-center gap-1"
              >
                {visibleNav.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={navLinkClass}
                    >
                      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      {item.label}
                    </NavLink>
                  );
                })}

                {role === "admin" && (
                  <div ref={systemMenuRef} className="relative">
                    <button
                      type="button"
                      onClick={() => setSystemMenuOpen((prev) => !prev)}
                      aria-expanded={systemMenuOpen}
                      aria-haspopup="menu"
                      className={`inline-flex cursor-pointer items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                        isSystemActive || systemMenuOpen
                          ? "bg-elevated text-ink"
                          : "text-ink-secondary hover:bg-elevated hover:text-ink"
                      }`}
                    >
                      Sistem
                      <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>

                    {systemMenuOpen && (
                      <div
                        role="menu"
                        className="absolute top-full left-0 mt-1.5 w-52 rounded-md border border-border bg-surface p-1 shadow-lg"
                      >
                        {SYSTEM_NAV.map((item) => {
                          const Icon = item.icon;
                          return (
                            <NavLink
                              key={item.to}
                              to={item.to}
                              role="menuitem"
                              className={({ isActive }) =>
                                `flex items-center gap-2 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                                  isActive
                                    ? "bg-primary text-primary-fg"
                                    : "text-ink-secondary hover:bg-elevated hover:text-ink"
                                }`
                              }
                            >
                              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                              {item.label}
                            </NavLink>
                          );
                        })}
                        <a
                          href="/api/health"
                          target="_blank"
                          rel="noreferrer"
                          role="menuitem"
                          className="flex items-center gap-2 rounded px-2.5 py-2 text-xs font-medium text-ink-secondary hover:bg-elevated hover:text-ink"
                        >
                          <Activity className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          Health JSON
                        </a>
                      </div>
                    )}
                  </div>
                )}
              </nav>
            )}
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="icon"
              size="sm"
              onClick={toggleTheme}
              aria-label={
                theme === "dark"
                  ? "Ubah ke mode terang"
                  : "Ubah ke mode gelap"
              }
              title={theme === "dark" ? "Mode Terang" : "Mode Gelap"}
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>

            {role && user && (
              <div className="topbar-desktop-nav items-center gap-2 border-l border-border pl-2.5">
                <span className="max-w-[120px] truncate text-xs font-medium text-ink-secondary">
                  {user}
                </span>
                <RoleBadge role={role} />
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => void logout()}
                  leftIcon={<LogOut className="h-3.5 w-3.5" aria-hidden="true" />}
                >
                  Keluar
                </Button>
              </div>
            )}

            {role && (
              <Button
                variant="icon"
                size="sm"
                className="topbar-mobile-toggle"
                onClick={() => setMobileOpen((prev) => !prev)}
                aria-expanded={mobileOpen}
                aria-controls="mobile-nav-drawer"
                aria-label={mobileOpen ? "Tutup menu navigasi" : "Buka menu navigasi"}
              >
                {mobileOpen ? (
                  <X className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Menu className="h-4 w-4" aria-hidden="true" />
                )}
              </Button>
            )}
          </div>
        </div>

        {/* Mobile Drawer (<= 860px) */}
        {role && mobileOpen && (
          <div
            id="mobile-nav-drawer"
            className="topbar-mobile-drawer border-t border-border bg-elevated px-4 py-3"
          >
            <div className="mb-3 flex items-center justify-between border-b border-border pb-2.5">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-ink">{user}</span>
                <RoleBadge role={role} />
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void logout()}
                leftIcon={<LogOut className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Keluar
              </Button>
            </div>
            <nav aria-label="Navigasi Mobile" className="flex flex-col gap-1">
              {visibleNav.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) =>
                      `flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium ${
                        isActive
                          ? "bg-primary text-primary-fg"
                          : "text-ink-secondary hover:bg-surface hover:text-ink"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {item.label}
                  </NavLink>
                );
              })}

              {role === "admin" && (
                <>
                  <div className="mt-2 px-3 text-[11px] font-semibold tracking-wider text-muted uppercase">
                    Sistem
                  </div>
                  {SYSTEM_NAV.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        className={({ isActive }) =>
                          `flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium ${
                            isActive
                              ? "bg-primary text-primary-fg"
                              : "text-ink-secondary hover:bg-surface hover:text-ink"
                          }`
                        }
                      >
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {item.label}
                      </NavLink>
                    );
                  })}
                </>
              )}
            </nav>
          </div>
        )}
      </header>

      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-5"
      >
        <Outlet />
      </main>

      <footer className="border-t border-border bg-surface px-4 py-3 text-center text-xs text-muted">
        Smart Gate System · WIB (GMT+7) · SQLite WAL + YOLOv11n ONNX + PaddleOCR
        {appVersion ? ` · v${appVersion}` : ""}
      </footer>
    </div>
  );
}
