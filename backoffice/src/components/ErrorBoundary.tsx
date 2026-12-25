import { Component, type ErrorInfo, type ReactNode } from "react";
import { reportBackofficeError } from "../api/telemetry";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    void reportBackofficeError({
      message: error.message || "Error no controlado en la interfaz del Backoffice",
      detail: [error.stack, info.componentStack].filter(Boolean).join("\n"),
      error_code: "UI_RENDER_ERROR",
    });
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 text-slate-100">
          <div className="max-w-md rounded-lg border border-rose-500/40 bg-slate-900 p-6 text-center shadow-lg">
            <h1 className="text-lg font-semibold text-rose-300">Se produjo un error inesperado</h1>
            <p className="mt-2 text-xs text-slate-400">
              El incidente ha sido registrado para su revisión. Recarga la página para continuar.
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="mt-4 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
            >
              Recargar
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
