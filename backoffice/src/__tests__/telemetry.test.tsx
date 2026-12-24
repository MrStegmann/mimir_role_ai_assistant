import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { TelemetryPage } from "../pages/TelemetryPage";

const MOCK_SUMMARY = {
  total_interactions: 2,
  avg_latency_ms: 210,
  p95_latency_ms: 350,
  error_fallback_count: 1,
  error_fallback_rate: 50,
  guardrail_triggered_count: 1,
  timeout_risk_counts: { ok: 1, warning: 0, critical: 1 },
  decision_counts: { llm_generated: 1, llm_timeout_fallback: 1 },
  source_counts: { discord: 1, backoffice: 1 },
};

const MOCK_LIST = {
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
  ],
  total: 1,
  page: 1,
  page_size: 25,
  total_pages: 1,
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

function renderWithQuery(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

describe("Telemetry Backoffice Section", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders navigation link to Telemetría when authenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/auth/me")) {
        return new Response(
          JSON.stringify({ authenticated: true, username: "admin" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry?")) {
        return new Response(JSON.stringify(MOCK_LIST), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderWithQuery(
      <MemoryRouter initialEntries={["/telemetry"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Telemetría" })).toBeInTheDocument();
      expect(screen.getByText("Telemetría LLM")).toBeInTheDocument();
    });
  });

  it("renders KPIs, validates inverted date range, and opens detail drawer on row click", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/admin/telemetry/summary")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/admin/telemetry/int-1")) {
        return new Response(JSON.stringify(MOCK_DETAIL), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_LIST), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderWithQuery(<TelemetryPage />);

    await waitFor(() => {
      expect(screen.getByTestId("kpi-total")).toHaveTextContent("2");
      expect(screen.getByTestId("kpi-avg-latency")).toHaveTextContent("210 ms");
      expect(screen.getByTestId("kpi-p95-latency")).toHaveTextContent("350 ms");
      expect(screen.getByText("¿Cómo funciona la iniciativa?")).toBeInTheDocument();
    });

    // Open detail drawer
    fireEvent.click(screen.getByText("¿Cómo funciona la iniciativa?"));
    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "Detalle de interacción" })).toBeInTheDocument();
      expect(screen.getByText("manual_combate.md")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Copiar pregunta" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Copiar respuesta" })).toBeInTheDocument();
    });

    // Close drawer
    fireEvent.click(screen.getByRole("button", { name: "Cerrar detalle" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    // Inverted date validation
    fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "2026-12-25T10:00" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2026-12-20T10:00" } });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/no puede ser posterior/i);
    });
  });

  it("shows empty state and disables export when zero interactions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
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

    renderWithQuery(<TelemetryPage />);

    await waitFor(() => {
      expect(
        screen.getByText("No hay registros de telemetría para los filtros actuales.")
      ).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Exportar CSV" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Exportar JSON" })).toBeDisabled();
    });
  });

  it("shows error state with retry button on API failure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "MongoDB no disponible." }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      })
    );

    renderWithQuery(<TelemetryPage />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("MongoDB no disponible.");
      expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    });
  });
});
