import { Activity, BookOpen, LogOut, MessageSquare, Shield } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "./ProtectedRoute";

export function Layout() {
  const { username, logout } = useAuth();

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-2 font-semibold text-amber-400">
              <Shield className="h-5 w-5" />
              <span>DMAI Backoffice</span>
            </div>
            <nav className="flex items-center gap-1" aria-label="Navegación principal">
              <NavLink
                to="/documents"
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-amber-500/15 text-amber-300"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <BookOpen className="h-4 w-4" />
                Manuales
              </NavLink>
              <NavLink
                to="/chat"
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-amber-500/15 text-amber-300"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <MessageSquare className="h-4 w-4" />
                Chat de pruebas
              </NavLink>
              <NavLink
                to="/telemetry"
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-amber-500/15 text-amber-300"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Activity className="h-4 w-4" />
                Telemetría
              </NavLink>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {username && (
              <span className="hidden text-xs text-slate-400 sm:inline">
                Admin: <strong className="text-slate-200">{username}</strong>
              </span>
            )}
            <button
              type="button"
              onClick={() => void logout()}
              className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Cerrar sesión
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
