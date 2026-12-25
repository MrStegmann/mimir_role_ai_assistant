import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const MOCK_SUMMARY = {
  total_interactions: 3,
  log_count: 2,
  error_count: 1,
  avg_latency_ms: 210,
  p95_latency_ms: 350,
  error_fallback_count: 1,
  error_fallback_rate: 33.3,
  guardrail_triggered_count: 1,
  timeout_risk_counts: { ok: 2, warning: 0, critical: 1 },
  decision_counts: { llm_generated: 2, component_error: 1 },
  origin_counts: { log_interaction: 2, error_discord_bot: 1 },
  source_counts: { discord: 2, backoffice: 1 },
};

const MOCK_PAGE_1 = {
  items: [
    {
      interaction_id: "int-1",
      created_at: "2026-12-25T10:00:00Z",
      record_type: "log",
      origin: "log_interaction",
      source: "discord",
      session_key: "discord:thread:1",
      user_id_hash: "a".repeat(64),
      query_preview: "¿Cómo funciona la iniciativa?",
      response_preview: "Tira 1d20 + destreza.",
      intent: "rules_query",
      decision: "llm_generated",
      latency_ms: 120,
      timeout_risk: "ok",
      guardrail_triggered: false,
      retrieved_count: 1,
      executed_tools: ["rules_rag"],
      query_truncated: false,
      response_truncated: false,
    },
    {
      interaction_id: "int-2",
      created_at: "2026-12-25T09:50:00Z",
      record_type: "log",
      origin: "log_interaction",
      source: "backoffice",
      session_key: "admin:sess-1",
      user_id_hash: null,
      query_preview: "Consulta de prueba backoffice",
      response_preview: "Respuesta backoffice.",
      intent: "rules_query",
      decision: "llm_generated",
      latency_ms: 180,
      timeout_risk: "ok",
      guardrail_triggered: false,
      retrieved_count: 1,
      executed_tools: ["rules_rag"],
      query_truncated: false,
      response_truncated: false,
    },
  ],
  total: 3,
  page: 1,
  page_size: 25,
  total_pages: 2,
};

const MOCK_PAGE_2 = {
  items: [
    {
      interaction_id: "err-3",
      created_at: "2026-12-25T09:00:00Z",
      record_type: "error",
      origin: "error_discord_bot",
      source: null,
      session_key: "system",
      user_id_hash: null,
      query_preview: "Timeout en discord-bot",
      response_preview: null,
      intent: "system_event",
      decision: "component_error",
      latency_ms: null,
      timeout_risk: "ok",
      guardrail_triggered: false,
      retrieved_count: 0,
      executed_tools: [],
      query_truncated: false,
      response_truncated: false,
    },
  ],
  total: 3,
  page: 2,
  page_size: 25,
  total_pages: 2,
};

const MOCK_ERROR_DETAIL = {
  interaction_id: "err-3",
  created_at: "2026-12-25T09:00:00Z",
  record_type: "error",
  origin: "error_discord_bot",
  source: null,
  session_key: "system",
  user_id_hash: null,
  query: "Timeout conectando con api-agent",
  query_truncated: false,
  response: null,
  response_truncated: false,
  intent: "system_event",
  decision: "component_error",
  llm_invoked: false,
  persistence_available: true,
  latency_ms: null,
  queue_wait_ms: null,
  generation_ms: null,
  timeout_risk: "ok",
  retrieved_count: 0,
  max_score: null,
  sources: [],
  executed_tools: [],
  guardrail_triggered: false,
  failure_type: "runtime",
  guardrail_layer: "runtime",
  error_code: "timeout",
};

function renderApp(initialEntries: string[] = ["/telemetry"]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function mockAuthResponse() {
  return new Response(JSON.stringify({ authenticated: true, username: "admin" }), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Telemetry Backoffice Section (dmai_telemetry)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    if (!URL.createObjectURL) {
      Object.defineProperty(URL, "createObjectURL", {
        writable: true,
        value: vi.fn(() => "blob:mock-url"),
      });
    } else {
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock-url");
    }
    if (!URL.revokeObjectURL) {
      Object.defineProperty(URL, "revokeObjectURL", {
        writable: true,
        value: vi.fn(),
      });
    } else {
      vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    }
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  });

  it("renders KPIs Logs vs Errores, badges, and Tipo/Origen filters", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_1), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry?record_type=log&origin=log_interaction"]);

    await waitFor(() => {
      expect(screen.getByTestId("kpi-total")).toHaveTextContent("3");
      expect(screen.getByTestId("kpi-logs-vs-errors")).toHaveTextContent("2 logs · 1 errores");
      expect(screen.getByLabelText("Tipo")).toHaveValue("log");
      expect(screen.getByLabelText("Origen")).toHaveValue("log_interaction");
      expect(screen.getAllByText("log_interaction").length).toBeGreaterThan(0);
    });
  });

  it("renders dedicated detail page for error_discord_bot with 'No aplica' metadata", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/err-3")) {
        return new Response(JSON.stringify(MOCK_ERROR_DETAIL), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_2), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry/err-3"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Detalle de interacción" })).toBeInTheDocument();
      expect(screen.getByText("error_discord_bot")).toBeInTheDocument();
      expect(screen.getByText("timeout")).toBeInTheDocument();
      expect(screen.getAllByText("No aplica").length).toBeGreaterThan(0);
    });
  });

  it("persists mixed log+error selection across pages and exports Markdown report", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/admin/telemetry/export") && init?.method === "POST") {
        return new Response("# Reporte mixto", {
          status: 200,
          headers: {
            "Content-Type": "text/markdown; charset=utf-8",
            "X-Telemetry-Export-Count": "2",
            "X-Telemetry-Total-Matching": "2",
            "X-Telemetry-Limit": "500",
            "X-Telemetry-Truncated": "false",
          },
        });
      }
      if (url.includes("page=2")) {
        return new Response(JSON.stringify(MOCK_PAGE_2), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_1), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry"]);

    await waitFor(() => {
      expect(screen.getByLabelText("Seleccionar interacción int-1")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("Seleccionar interacción int-1"));
    fireEvent.click(screen.getByRole("button", { name: "Página siguiente" }));

    await waitFor(() => {
      expect(screen.getByLabelText("Seleccionar interacción err-3")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByLabelText("Seleccionar interacción err-3"));

    fireEvent.click(screen.getByRole("button", { name: "Generar reporte profesional (.md)" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/admin/telemetry/export",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            format: "md",
            interaction_ids: ["int-1", "err-3"],
          }),
        })
      );
    });

    fireEvent.change(screen.getByLabelText("Tipo"), { target: { value: "error" } });
    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "Acciones para registros seleccionados" })
      ).not.toBeInTheDocument();
    });
  });

  it("shows empty state and disables export when zero records", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(
          JSON.stringify({
            total_interactions: 0,
            log_count: 0,
            error_count: 0,
            avg_latency_ms: null,
            p95_latency_ms: null,
            error_fallback_count: 0,
            error_fallback_rate: 0,
            guardrail_triggered_count: 0,
            timeout_risk_counts: { ok: 0, warning: 0, critical: 0 },
            decision_counts: {},
            origin_counts: {},
            source_counts: {},
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({ items: [], total: 0, page: 1, page_size: 25, total_pages: 0 }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });

    renderApp(["/telemetry"]);

    await waitFor(() => {
      expect(
        screen.getByText("No hay registros de telemetría para los filtros actuales.")
      ).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Exportar CSV" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Exportar JSON" })).toBeDisabled();
    });
  });

  it("shows 404 state on unknown interaction detail", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      return new Response(JSON.stringify({ detail: "Registro no encontrado" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry/missing-id"]);

    await waitFor(() => {
      expect(screen.getByText("Registro no encontrado")).toBeInTheDocument();
    });
  });

  it("shows 503 error banner and retries on click", async () => {
    let attempts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      attempts += 1;
      if (attempts <= 2) {
        return new Response(JSON.stringify({ detail: "Almacenamiento no disponible" }), {
          status: 503,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_1), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry"]);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Almacenamiento no disponible");
    });

    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    await waitFor(() => {
      expect(screen.getByTestId("kpi-total")).toHaveTextContent("3");
    });
  });

  it("preserves filters when returning from detail page via 'Volver atrás'", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry/err-3")) {
        return new Response(JSON.stringify(MOCK_ERROR_DETAIL), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_2), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry?record_type=error&origin=error_discord_bot"]);

    await waitFor(() => {
      expect(screen.getByText("Timeout en discord-bot")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Timeout en discord-bot"));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Detalle de interacción" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Volver atrás" }));

    await waitFor(() => {
      expect(screen.getByLabelText("Tipo")).toHaveValue("error");
      expect(screen.getByLabelText("Origen")).toHaveValue("error_discord_bot");
    });
  });
});
