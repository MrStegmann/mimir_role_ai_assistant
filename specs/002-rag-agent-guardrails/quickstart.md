# Quickstart: Agente Conversacional con Guardrails y Creación Guiada

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-11-27

## 1. Prerrequisitos

- Python 3.11+ y `uv` instalado.
- Instancias accesibles por URI de **Qdrant** y **MongoDB**.
- Variables de entorno configuradas en `.env` (a partir de `.env.example`, sin exponer datos sensibles):
  - `QDRANT_URI`, `QDRANT_API` (opcional según instancia), `QDRANT_COLLECTION`, `RAG_TOP_K`, `RAG_SCORE_THRESHOLD`
  - `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`, `LLM_QUANTIZATION`, `LLM_DEVICE`, `LLM_MAX_NEW_TOKENS`, `HF_TOKEN` (opcional)
  - `MONGO_URI`, `MONGODB_DB`, `SESSION_HISTORY_WINDOW`

## 2. Verificar Corpus Base en Qdrant y MongoDB

1. Asegurar que el corpus de `docs/manual/` está indexado contra `QDRANT_URI` y registrado en la colección `documents` de `MONGO_URI`:
   ```powershell
   cd agent
   uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual
   ```

## 3. Ejecutar la Suite de Pruebas Automatizadas

Desde `agent/`:
```powershell
uv run pytest
```
Esto valida de forma rápida (con dobles deterministas en memoria para el LLM, Qdrant y MongoDB):
- Pre-filtro determinista (saludos, fuera de dominio, sistemas externos prohibidos, inyección de prompt, intención de personaje).
- Flujo obligatorio *Tool-First* de LangGraph (ninguna generación sin consulta previa a Qdrant).
- Corte exacto `"No tengo datos sobre esa consulta en el manual"` cuando no hay fragmentos sobre `RAG_SCORE_THRESHOLD`.
- Calentamiento en segundo plano (`DeferredLocalLLMClient`), uso de `dtype` nativo, serialización asíncrona del modelo `Qwen/Qwen2.5-0.5B-Instruct` y respuesta no bloqueante de `/health`.
- Persistencia de historial y ficha 1:1 en MongoDB vía URI + degradación con gracia si MongoDB no responde.

## 4. Validación End-to-End del Servicio FastAPI

1. Arrancar la API (calentamiento único no bloqueante de `Qwen/Qwen2.5-0.5B-Instruct` en `lifespan`):
   ```powershell
   cd agent
   uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000
   ```
2. Comprobar estado del servicio (`/health` responde `< 500 ms` e informa `model_id: "Qwen/Qwen2.5-0.5B-Instruct"`):
   ```powershell
   Invoke-RestMethod -Uri "http://localhost:8000/health"
   ```
3. Probar consulta válida con cita obligatoria:
   ```powershell
   $body = @{
     session_key = "admin:smoke1"
     query       = "¿Cómo funciona la iniciativa en combate?"
   } | ConvertTo-Json -Compress
   Invoke-RestMethod -Method Post -Uri "http://localhost:8000/agent/query" `
     -ContentType "application/json; charset=utf-8" `
     -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
   ```
   **Resultado esperado**: Respuesta generada con `Qwen/Qwen2.5-0.5B-Instruct` basada únicamente en el manual con bloque `Fuentes del manual:` y `llm_invoked: true`.
4. Probar corte determinista fuera de dominio y sin datos:
   ```powershell
   $body = @{
     session_key = "admin:smoke1"
     query       = "Dame una receta de tortilla de patatas"
   } | ConvertTo-Json -Compress
   Invoke-RestMethod -Method Post -Uri "http://localhost:8000/agent/query" `
     -ContentType "application/json; charset=utf-8" `
     -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
   ```
   **Resultado esperado**: `decision: "out_of_domain_cutoff"`, `llm_invoked: false`, respuesta en `< 1 s`.
5. Probar creación guiada y persistencia tras reinicio en MongoDB vía `MONGO_URI`:
   - Enviar turnos a `POST /agent/query` definiendo raza, profesión o hechizos bajo `session_key: "discord:thread:test-1"`.
   - Reiniciar `uvicorn` y consultar la ficha persistida:
     ```powershell
     Invoke-RestMethod -Uri "http://localhost:8000/agent/sessions/discord:thread:test-1/character"
     ```
   - **Resultado esperado**: La ficha parcial y el historial reciente siguen disponibles desde MongoDB.
6. Probar degradación con gracia ante indisponibilidad temporal de `MONGO_URI`:
   - Simular inaccesibilidad temporal del endpoint de MongoDB y enviar una consulta de reglas.
   - **Resultado esperado**: El agente responde la regla usando Qdrant y notifica que la persistencia no está disponible (`persistence_available: false`) sin exponer datos de conexión.
