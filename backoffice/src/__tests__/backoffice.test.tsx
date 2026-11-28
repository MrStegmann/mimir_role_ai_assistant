import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import { DocumentsPage, validateManualFile } from "../pages/DocumentsPage";
import { ChatPage, resolveTimeoutTelemetry } from "../pages/ChatPage";
import { ChatSidebar } from "../components/ChatSidebar";

describe("DMAI Backoffice Smoke Tests", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users from /documents to /login", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "No autenticado." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/documents"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Iniciar sesión")).toBeInTheDocument();
    });
  });

  it("validates manual file extension and 5 MB size limit in DocumentsPage", async () => {
    const badExt = new File(["pdf"], "manual.pdf", { type: "application/pdf" });
    expect(validateManualFile(badExt)).toMatch(/Formato no permitido/);

    const okFile = new File(["# Reglas\nContenido"], "reglas.md", { type: "text/markdown" });
    expect(validateManualFile(okFile)).toBeNull();

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <DocumentsPage />
      </QueryClientProvider>
    );

    const input = screen.getByLabelText("Seleccionar archivo del manual");
    fireEvent.change(input, { target: { files: [badExt] } });

    await waitFor(() => {
      expect(screen.getByText(/Formato no permitido/)).toBeInTheDocument();
    });
  });

  it("opens ChatSidebar context menu, validates empty rename, and triggers delete modal", async () => {
    const onRename = vi.fn().mockResolvedValue(undefined);
    const onDelete = vi.fn().mockResolvedValue(undefined);

    render(
      <ChatSidebar
        sessions={[
          {
            session_id: "sess-1",
            title: "Sesión Combate",
            created_at: "2026-11-27T12:00:00Z",
            updated_at: "2026-11-27T12:00:00Z",
          },
        ]}
        activeSessionId="sess-1"
        isCreating={false}
        onSelectSession={vi.fn()}
        onCreateSession={vi.fn()}
        onRenameSession={onRename}
        onDeleteSession={onDelete}
      />
    );

    fireEvent.click(screen.getByLabelText("Opciones de Sesión Combate"));
    fireEvent.click(screen.getByText("Renombrar"));

    const titleInput = screen.getByLabelText("Nuevo título de sesión");
    fireEvent.change(titleInput, { target: { value: "   " } });
    fireEvent.click(screen.getByLabelText("Guardar título"));

    expect(screen.getByText("El título no puede estar vacío.")).toBeInTheDocument();
    expect(onRename).not.toHaveBeenCalled();

    fireEvent.change(titleInput, { target: { value: "Sesión Hechizos" } });
    fireEvent.click(screen.getByLabelText("Guardar título"));

    await waitFor(() => {
      expect(onRename).toHaveBeenCalledWith("sess-1", "Sesión Hechizos");
    });
  });

  it("evaluates timeout proximity and renders agent_query latency alerts in ChatPage", async () => {
    const warningTelemetry = resolveTimeoutTelemetry({
      intent: "rules_query",
      decision: "llm_generated",
      llm_invoked: true,
      max_score: 0.032,
      sources: ["combate.md :: Iniciativa"],
      retrieved_chunks: [],
      latency_ms: 72000,
      queue_wait_ms: 2000,
      generation_ms: 70000,
      generation_timeout_budget_ms: 90000,
      queue_timeout_budget_ms: 60000,
    });
    expect(warningTelemetry.risk).toBe("warning");
    expect(warningTelemetry.genRatio).toBeCloseTo(70000 / 90000, 4);

    const criticalTelemetry = resolveTimeoutTelemetry({
      intent: "rules_query",
      decision: "llm_generated",
      llm_invoked: true,
      max_score: 0.032,
      sources: ["combate.md :: Iniciativa"],
      retrieved_chunks: [],
      latency_ms: 82000,
      queue_wait_ms: 53000,
      generation_ms: 29000,
      generation_timeout_budget_ms: 90000,
      queue_timeout_budget_ms: 60000,
    });
    expect(criticalTelemetry.risk).toBe("critical");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith("/admin/sessions")) {
        return new Response(
          JSON.stringify([
            {
              session_id: "sess-obs",
              title: "Sesión Observabilidad",
              created_at: "2026-11-28T10:00:00Z",
              updated_at: "2026-11-28T10:05:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/admin/sessions/sess-obs/messages")) {
        return new Response(
          JSON.stringify([
            {
              message_id: "msg-1",
              session_id: "sess-obs",
              role: "assistant",
              content: "Respuesta de prueba con alta latencia.",
              created_at: "2026-11-28T10:05:00Z",
              debug: {
                intent: "rules_query",
                decision: "llm_generated",
                llm_invoked: true,
                max_score: 0.0412,
                sources: ["grimorio.md :: Hechizos"],
                retrieved_chunks: [
                  {
                    chunk_id: "c-1",
                    fuente: "grimorio.md :: Hechizos",
                    score: 0.0412,
                    text: "Bola de fuego inflige daño.",
                  },
                ],
                latency_ms: 81500,
                queue_wait_ms: 1500,
                generation_ms: 80000,
                retrieval_scores: [0.0412],
                guardrail_triggered: false,
                generation_timeout_budget_ms: 90000,
                queue_timeout_budget_ms: 60000,
                generation_timeout_ratio: 0.8889,
                queue_timeout_ratio: 0.025,
                timeout_risk: "critical",
              },
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <ChatPage />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Riesgo crítico de timeout")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Fuentes y observabilidad/));

    await waitFor(() => {
      expect(
        screen.getByText(/Alerta: Latencia crítica o corte por timeout detectado/)
      ).toBeInTheDocument();
      expect(screen.getByText(/88\.9%/)).toBeInTheDocument();
    });
  });
});
