import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const MOCK_SUMMARY = {
  total_interactions: 3,
  avg_latency_ms: 210,
  p95_latency_ms: 350,
  error_fallback_count: 1,
  error_fallback_rate: 33.3,
  guardrail_triggered_count: 1,
  timeout_risk_counts: { ok: 2, warning: 0, critical: 1 },
  decision_counts: { llm_generated: 2, llm_timeout_fallback: 1 },
  source_counts: { discord: 2, backoffice: 1 },
};

const MOCK_PAGE_1 = {
  items: [
    {
      interaction_id: "int-1",
      created_at: "2026-12-24T10:00:00Z",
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
      created_at: "2026-12-24T09:50:00Z",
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
      interaction_id: "int-3",
      created_at: "2026-12-24T09:00:00Z",
      source: "discord",
      session_key: "discord:thread:2",
      user_id_hash: "b".repeat(64),
      query_preview: "Consulta página 2",
      response_preview: null,
      intent: "rules_query",
      decision: "llm_timeout_fallback",
      latency_ms: 350,
      timeout_risk: "critical",
      guardrail_triggered: true,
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

const MOCK_DETAIL = {
  interaction_id: "int-1",
  created_at: "2026-12-24T10:00:00Z",
  source: "discord",
  session_key: "discord:thread:1",
  user_id_hash: "a".repeat(64),
  query: "¿Cómo funciona la iniciativa?",
  query_truncated: false,
  response: "Tira **1d20** + destreza.",
  response_truncated: false,
  intent: "rules_query",
  decision: "llm_generated",
  llm_invoked: true,
  persistence_available: true,
  latency_ms: 120,
  queue_wait_ms: 10,
  generation_ms: 110,
  timeout_risk: "ok",
  retrieved_count: 1,
  max_score: 0.91,
  sources: [{ doc_id: "d1", fuente: "manual_combate.md", score: 0.91 }],
  executed_tools: ["rules_rag"],
  guardrail_triggered: false,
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

describe("Telemetry Backoffice Section", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    // Mock URL blob download APIs for jsdom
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

  it("renders navigation link to Telemetría when authenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry?")) {
        return new Response(JSON.stringify(MOCK_PAGE_1), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry"]);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Telemetría" })).toBeInTheDocument();
      expect(screen.getByText("Telemetría LLM")).toBeInTheDocument();
    });
  });

  it("navigates to dedicated detail page (no drawer), supports single exports, and returns with filters preserved", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry/int-1/export")) {
        return new Response("# Reporte", {
          status: 200,
          headers: {
            "Content-Type": "text/markdown; charset=utf-8",
            "X-Telemetry-Export-Count": "1",
            "X-Telemetry-Total-Matching": "1",
            "X-Telemetry-Limit": "500",
            "X-Telemetry-Truncated": "false",
          },
        });
      }
      if (url.includes("/admin/telemetry/int-1")) {
        return new Response(JSON.stringify(MOCK_DETAIL), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_PAGE_1), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry?source=discord"]);

    await waitFor(() => {
      expect(screen.getByTestId("kpi-total")).toHaveTextContent("3");
      expect(screen.getByText("¿Cómo funciona la iniciativa?")).toBeInTheDocument();
    });

    // Navigate to dedicated detail page
    fireEvent.click(screen.getByText("¿Cómo funciona la iniciativa?"));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Detalle de interacción" })).toBeInTheDocument();
      expect(screen.getByText("24/12/2026, 10:00:00")).toBeInTheDocument();
      expect(screen.getByText("manual_combate.md")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Copiar pregunta" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Copiar respuesta" })).toBeInTheDocument();
    });

    // Trigger single Markdown report download
    fireEvent.click(screen.getByRole("button", { name: "Reporte profesional (.md)" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/admin/telemetry/int-1/export?format=md",
        expect.objectContaining({ method: "GET", credentials: "include" })
      );
    });

    // Return back preserving filters
    fireEvent.click(screen.getByRole("button", { name: "Volver atrás" }));
    await waitFor(() => {
      expect(screen.getByText("Telemetría LLM")).toBeInTheDocument();
      expect(screen.getByLabelText("Origen")).toHaveValue("discord");
    });

    // Inverted date validation
    fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "2026-12-25T10:00" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2026-12-20T10:00" } });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/no puede ser posterior/i);
    });
  });

  it("shows clear not-found state on /telemetry/:interactionId when API returns 404", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      return new Response(JSON.stringify({ detail: "Interacción no encontrada." }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry/id-inexistente"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Registro no encontrado" })).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Volver al listado de Telemetría" })
      ).toBeInTheDocument();
    });
  });

  it("persists selection across pages, exports selected records, and resets selection when filters change", async () => {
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
        return new Response("# Reporte selección", {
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

    // Select one row on page 1
    fireEvent.click(screen.getByLabelText("Seleccionar interacción int-1"));
    const selectionBar = screen.getByRole("region", { name: "Acciones para registros seleccionados" });
    expect(selectionBar).toHaveTextContent("1 registro seleccionado");

    // Go to page 2 and select another row -> total should be 2
    fireEvent.click(screen.getByRole("button", { name: "Página siguiente" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Seleccionar interacción int-3")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByLabelText("Seleccionar interacción int-3"));
    expect(
      screen.getByRole("region", { name: "Acciones para registros seleccionados" })
    ).toHaveTextContent("2 registros seleccionados");

    // Generate professional Markdown report for the selection
    fireEvent.click(screen.getByRole("button", { name: "Generar reporte profesional (.md)" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/admin/telemetry/export",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            format: "md",
            interaction_ids: ["int-1", "int-3"],
          }),
        })
      );
    });

    // Change filter -> selection must reset
    fireEvent.change(screen.getByLabelText("Origen"), { target: { value: "discord" } });
    await waitFor(() => {
      expect(
        screen.queryByRole("region", { name: "Acciones para registros seleccionados" })
      ).not.toBeInTheDocument();
    });
  });

  it("shows empty state and disables export when zero interactions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(
          JSON.stringify({
            total_interactions: 0,
            avg_latency_ms: null,
            p95_latency_ms: null,
            error_fallback_count: 0,
            error_fallback_rate: 0,
            guardrail_triggered_count: 0,
            timeout_risk_counts: { ok: 0, warning: 0, critical: 0 },
            decision_counts: {},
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

  it("shows error state with retry button on API failure", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) return mockAuthResponse();
      return new Response(JSON.stringify({ detail: "MongoDB no disponible." }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderApp(["/telemetry"]);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("MongoDB no disponible.");
      expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    });
  });
});
