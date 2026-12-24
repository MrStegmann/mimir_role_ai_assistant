# Feature Specification: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature Branch**: `007-harness-security-hardening`

**Created**: 2026-12-21

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: User description: "Remediación exhaustiva derivada de la auditoría técnica de fiabilidad y seguridad del arnés y guardrails de DMAI (Mimir)..."

## Clarifications & Audit Reconciliation (2026-12-24)

- **Umbral real de `rules_rag_score_threshold`**: La especificación original indicaba `0.48` como default cuando la variable no está definida; en el código real (`agent/src/dmai_agent/config.py`), `effective_rules_rag_score_threshold` devuelve **`0.25`** cuando `RULES_RAG_SCORE_THRESHOLD` está vacía (nunca hereda `rag_score_threshold=0.015`). El parámetro por defecto de `build_rules_rag_subgraph()` y `docker-compose.yml` es **`0.48`**, mientras que `.env.example` define `0.25`.
- **Guardia de salida ampliada (`output_guard.py`)**: Además del bloqueo por secretos/prompt leak (`SAFE_OUTPUT_BLOCK_MESSAGE`, `failure_type="security"`) y redacción *in situ* de correos/teléfonos y cabeceras `Fuentes:`, el código incluye bloqueo de tono hostil/profano (`SAFE_TONE_BLOCK_MESSAGE`, `failure_type="content"`), eliminación de prefijo `Mímir:` y eliminación de etiquetas `(Fragmento N)` / `[Fragmento N]`.
- **Atomicidad real en `admin_documents.py`**:
  - En ediciones `.csv`: reemplaza el archivo físico primero y lo revierte ante fallo de sincronización en MongoDB.
  - En ediciones `.md`/`.txt`: segmenta el archivo temporal y reindexa Qdrant **antes** de `os.replace(tmp_path, target_path)` (no ejecuta rollback en Qdrant si fallase `os.replace`).
- **Doble sanitización de logs (`logging_setup.py`)**: Aplica `sanitizing_filter` sobre mensaje y diccionario `extra`, más `_wrap_sanitizing_sink` sobre el string JSON serializado.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Autenticación de Servicio, Aislamiento de Propietario y Arranque *Fail-Closed* (Priority: P1)

Como operador, quiero que los endpoints `/agent/*` exijan token de servicio válido, que las operaciones sobre campañas/notas validen `owner_user_id` y que el arranque se detenga ante secretos ausentes, cortos o de ejemplo.

**Acceptance Scenarios**:

1. **Given** cualquier petición a `/agent/*` sin `X-Agent-Service-Token` válido (comparado en tiempo constante con `hmac.compare_digest`), **When** entra a `verify_agent_service_token`, **Then** registra `harness_guardrail` (`failure_type="security"`, `layer="input"`, `reason="unauthorized_service"`) y responde `401`.
2. **Given** `PATCH /agent/campaigns/{campaign_id}` con un `owner_user_id` distinto al propietario, **When** `MongoPersistenceService.update_campaign` valida pertenencia, **Then** lanza `PermissionError` y responde `403`.
3. **Given** `JWT_SECRET` o `AGENT_SERVICE_TOKEN` ausentes, `< 32` chars o en lista negra de placeholders (`changeme`, `secret`, `default`, `replace_with_*`), o `ADMIN_PASSWORD_HASH` que no empiece por `$2a$`/`$2b$`/`$2y$` o `< 59` chars, **When** arranca `Settings`, **Then** falla explícitamente (*fail-closed*).
4. **Given** 5 intentos fallidos de login admin desde el mismo `request.client.host` en 15 minutos (`900s`), **When** llega un nuevo intento, **Then** `LoginRateLimiter` devuelve `429` con cabecera `Retry-After`.

---

### User Story 2 - Invariantes de Evidencia y Anti-Relleno en Catálogos CSV (Priority: P1)

Como jugador, quiero que las búsquedas estructuradas respeten umbrales, no devuelvan filas arbitrarias cuando no hay coincidencia literal y no hereden umbrales legados bajos.

**Acceptance Scenarios**:

1. **Given** `RULES_RAG_SCORE_THRESHOLD` vacía en `.env`, **When** se evalúa `settings.effective_rules_rag_score_threshold`, **Then** retorna `0.25` sin heredar `rag_score_threshold` (`0.015`).
2. **Given** una consulta sobre un nombre de entidad específico sin coincidencia en `CsvCatalogStore`, **When** se ejecuta `MongoCsvTool`, **Then** devuelve lista vacía en lugar de filas top-N arbitrarias.
3. **Given** un tipo de magia no presente en los valores distintos reales de `spells`, **When** `resolve_requested_magic_school` evalúa la consulta, **Then** falla cerrado con `error="unregistered_magic_type"`.

---

### User Story 3 - Aislamiento de Datos No Fiables y Guardia Determinista de Salida (Priority: P1)

Como operador de seguridad, quiero neutralizar inyecciones indirectas mediante delimitadores no predecibles por petición y verificar deterministamente toda salida antes de entregarla.

**Acceptance Scenarios**:

1. **Given** contenido externo (manual, CSV, consulta, historial, borrador), **When** pasa por `build_untrusted_block` / `wrap_untrusted_data` (`prompt_isolation.py`), **Then** neutraliza marcas falsas (`[CONTEXTO DEL MANUAL]`, `[EVIDENCIA (DEL MANUAL)]`, `[BORRADOR A AUDITAR]`, `[CONSULTA]`, `fuentes del manual:`, `<untrusted_...>`) y envuelve en `<untrusted_{label}_{nonce}>...</untrusted_{label}_{nonce}>` con `secrets.token_hex(8)`.
2. **Given** una respuesta final generada o formateada, **When** atraviesa `verify_output(text, system_prompts=...)`, **Then**:
   - **Bloqueo duro (`security`)**: si contiene URIs (`mongodb(+srv)://`, `postgres(ql)://`, `redis://`, `amqp://`), Bearer tokens, `sk-...`, tokens de Discord, asignaciones de secretos, hashes bcrypt, JWT o fragmentos literales del system prompt (ventana deslizante `min_window=64`, `step=8`), reemplaza por `SAFE_OUTPUT_BLOCK_MESSAGE`.
   - **Bloqueo duro (`content`)**: si coincide con `_TONE_VIOLATION_RE`, reemplaza por `SAFE_TONE_BLOCK_MESSAGE`.
   - **Saneamiento *in situ***: elimina prefijo `Mímir:`, cabeceras `Fuentes del manual:`/`Fuentes:`/`Sources:`, etiquetas `(Fragmento N)`/`[Fragmento N]` y redacta correos (`[correo redactado]`) y teléfonos (`[teléfono redactado]`).

---

### User Story 4 - Seguridad de Herramientas, Confirmaciones Humanas y Operación Administrativa (Priority: P2)

Como jugador y administrador, quiero argumentos de herramientas validados con correlación única, listas blancas de columnas, respeto estricto de confirmaciones humanas y operaciones de archivo seguras.

**Acceptance Scenarios**:

1. **Given** argumentos JSON corruptos o no-dict en `generate_with_tools`, **When** `OllamaLLMClient` procesa la llamada, **Then** emite `harness_guardrail` (`failure_type="structural"`, `layer="tool_guard"`, `reason="invalid_tool_args"`), conserva `tool_call_id` y devuelve JSON de error controlado sin ejecutar con `{}`.
2. **Given** filtros dinámicos con claves desconocidas o prefijos `_`/`$`, **When** `validate_filter_columns` evalúa el filtro, **Then** descarta/rechaza las claves no autorizadas.
3. **Given** `pending_reset_confirmation=True` en la sesión, **When** el jugador responde `"cancelar"`, **Then** `workflow.py` preserva la confirmación humana antes de delegar a `rules_rag`, cancelando el reinicio y conservando la ficha.
4. **Given** un identificador de sesión inválido en esquemas Pydantic (`extra="forbid"`), **When** se intenta persistir o consultar, **Then** es rechazado con `422`.
5. **Given** operaciones administrativas de documentos (`admin_documents.py`), **When** se lee/escribe/borra, **Then** `_resolve_contained_path` valida `is_relative_to(manual_dir)`, usa escritura atómica y emite `admin_document_audit`.

## Requirements *(mandatory)*

- **FR-001**: Todos los endpoints `/agent/*` DEBEN exigir `X-Agent-Service-Token` (`hmac.compare_digest`); `/agent/campaigns/{id}` DEBE validar `owner_user_id` (`403` si difiere).
- **FR-002**: `Settings` DEBE fallar cerrado al arrancar si `JWT_SECRET` o `AGENT_SERVICE_TOKEN` tienen `< 32` chars o son placeholders, o si `ADMIN_PASSWORD_HASH` no es bcrypt válido.
- **FR-003**: `LoginRateLimiter` DEBE bloquear con `429` tras 5 intentos fallidos en 15 minutos por IP; CORS restringido a métodos/cabeceras explícitos y `BACKOFFICE_CORS_ORIGINS`.
- **FR-004**: `effective_rules_rag_score_threshold` DEBE mantenerse en `0.25` (o valor explícito en `.env`) sin heredar `rag_score_threshold` (`0.015`).
- **FR-005**: `prompt_isolation.py` DEBE encapsular datos no fiables con nonce por petición y neutralizar marcas de control.
- **FR-006**: `output_guard.py` DEBE aplicar bloqueo duro ante secretos/prompt-leak/tono hostil y saneamiento *in situ* ante PII, `Mímir:`, cabeceras de fuentes y `(Fragmento N)`.
- **FR-007**: `OllamaLLMClient.generate_with_tools` DEBE rechazar argumentos malformados conservando `tool_call_id` y registrar `harness_guardrail`.
- **FR-008**: `pending_reset_confirmation` DEBE evaluarse antes de delegar a `rules_rag`.
- **FR-009**: `logging_setup.py` DEBE aplicar doble sanitización (filtro + sink) y `discord/src/dmai_discord/main.py` sanitizar logs del bot y no serializar `None` como `"None"`.
- **FR-010**: Suite offline determinista (`test_harness_security.py`, `test_agent_client_security.py`) verificando todos los controles sin red ni servicios externos.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de peticiones sin token de servicio o con propietario cruzado rechazadas (`401` / `403`).
- **SC-002**: 100% de arranques con secretos débiles/placeholders detenidos antes de servir tráfico.
- **SC-003**: 100% de fugas simuladas de secretos, prompt leaks, tono hostil y PII contenidas por `verify_output`.
- **SC-004**: 0% de logs en `DEBUG`/`INFO` con consultas crudas, prompts o secretos.
- **SC-005**: 100% de tests de seguridad del arnés pasando offline de forma determinista.

## Assumptions

- `LoginRateLimiter` es en memoria por instancia de proceso.
- La eliminación administrativa de documentos es permanente (disco + MongoDB + Qdrant) con traza `admin_document_audit`.
