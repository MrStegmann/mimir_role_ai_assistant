# Quickstart: Validación de RAG y Guardrails para Ollama

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-12-02

## Prerrequisitos

1. Instancia local de **Ollama** ejecutándose con el modelo configurado descargado (`ollama list`).
2. Corpus del manual indexado en **Qdrant** (`QDRANT_URI`) según `001-corpus-rag-qdrant`.
3. Instancia de **MongoDB** accesible mediante `MONGO_URI`.
4. Archivo `.env` en la raíz del repositorio (basado en `.env.example`) con todas las variables obligatorias, incluyendo `OLLAMA_BASE_URL` y `OLLAMA_MODEL` sin valores vacíos.

## Arranque y Validación de Entorno

1. **Validación estricta de `.env` (FR-002)**:
   - Ejecutar `api-agent` o `discord-bot` sin `OLLAMA_BASE_URL` o `OLLAMA_MODEL` definidos: el proceso debe fallar de forma inmediata y explícita con error de validación, sin usar ningún modelo ni URL hardcodeada.
2. **Arranque normal con `uv`**:
   ```powershell
   cd agent
   uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000
   ```
3. **Comprobación de salud no bloqueante (FR-003, SC-006)**:
   - Consultar `GET http://localhost:8000/health` (incluso durante una generación activa en Ollama).
   - Resultado esperado: HTTP `200`, respuesta en `< 500 ms`, `model_id` coincidente con `OLLAMA_MODEL` y estado saludable de Qdrant y MongoDB.

## Escenarios de Validación End-to-End

### 1. Saludo Natural por Ollama (SC-001, FR-005)
- **Acción**: Enviar `POST /agent/query` con `{"session_key": "admin:smoke-1", "query": "¡Hola! ¿Cómo estás?"}`.
- **Resultado esperado**: `intent="greeting"`, `decision="greeting_llm"`, `llm_invoked=true`, respuesta natural y cercana generada por Ollama sin requerir fragmentos de Qdrant.

### 2. Rechazo Fuera de Dominio y Saludo Mixto (SC-003, FR-006)
- **Acción A**: Enviar `POST /agent/query` con `{"session_key": "admin:smoke-1", "query": "Dame una receta de paella"}` o `"¿Cómo funciona un paladín en D&D 5e?"`.
- **Resultado esperado A**: `intent="out_of_domain"`, `decision="out_of_domain_cutoff"`, `llm_invoked=false`, rechazo sin responder al tema externo.
- **Acción B**: Enviar `"Hola, ¿me das una receta de paella?"`.
- **Resultado esperado B**: Saludo cordial seguido del rechazo fuera de dominio, sin contenido de la receta.

### 3. Corte por Ausencia de Datos sin Invocar a Ollama (FR-007)
- **Acción**: Enviar `POST /agent/query` con una consulta inexistente en Qdrant ni en MongoDB (p. ej. `"¿Cuántos puntos de mana cuesta el hechizo Megalaser Cuántico?"`).
- **Resultado esperado**: `decision="no_data_cutoff"`, `llm_invoked=false`, respuesta exacta `"No tengo datos sobre esa consulta en el manual"`.

### 4. Respuesta Basada en Qdrant con Citas y Cero Relleno de Vacíos (SC-002, SC-004, FR-008, FR-009)
- **Acción**: Enviar `POST /agent/query` sobre una regla indexada pidiendo además un detalle no presente en el manual.
- **Resultado esperado**: `llm_invoked=true`, respuesta basada exclusivamente en los fragmentos recuperados con cita en `sources` (`payload.fuente`), e indicación explícita de que no dispone del detalle ausente sin inventarlo.

### 5. Contexto Validado para Consumidores Directos de Ollama (FR-001)
- **Acción**: Enviar `POST /agent/context` con la misma consulta de reglas y otra consulta fuera de dominio.
- **Resultado esperado**: Devuelve `allow_llm=true` con `system_prompt`, `user_prompt` y `sources` para la consulta válida; devuelve `allow_llm=false` y `cutoff_message` para la consulta fuera de dominio o sin datos.

### 6. Persistencia de Sesión y Ficha 1:1 tras Reinicio (SC-005, FR-010, FR-011)
- **Acción**: Definir atributos/raza en `"discord:thread:smoke-2"`, reiniciar `api-agent` y consultar `GET /agent/sessions/discord:thread:smoke-2/character` o enviar un nuevo turno.
- **Resultado esperado**: La ficha y el historial reciente siguen disponibles desde MongoDB bajo el mismo `session_key`.

### 7. Suite Automatizada
```powershell
cd agent
uv run pytest
```
- **Resultado esperado**: Todas las pruebas unitarias y de integración pasan sin errores ni valores hardcodeados de Ollama.

## Validación de Prevención de Contaminación CSV y Cohesión RAG (2026-12-17)

1. Enviar consulta de mecánica de clase mediante `POST /agent/context` o `POST /agent/query`:
   - `query`: `"¿Cómo funciona el abrazo de las sombras?"`
2. **Resultado esperado**:
   - `MongoCsvTool` no inyecta filas arbitrarias de `shadow_spells.csv` (`0` filas CSV si no hay coincidencia real).
   - Los fragmentos narrativos de `gu_a_oficial_para_usuarios_de_sombras_v1_0.md` (Sección 3: Procedimiento, Tabla `1d10` y Clarificaciones) permanecen completos en `valid_docs` y `sources` sin ser desplazados por truncado (`dropped_docs_count=0`).
   - La respuesta describe la Acción Adicional, tirada `1d10`, salvación de Voluntad, costes de Cordura y límites v1.0 sin mezclar columnas de tablas de hechizos.
