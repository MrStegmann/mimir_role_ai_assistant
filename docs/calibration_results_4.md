# Resultados de Calibración (Corrida 4) — Gran Libro de las Cosas (Mimir RAG)

> Registro de la **cuarta corrida** E2E (`19/19` casos) ejecutada tras los cambios P0/P1/P2 de `calibration-run3-failures` y las decisiones P3 en [AC_Calibration.md](./AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-21` (`~28m 24s` total) | OK |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app` sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.42:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` (`_MIN_REPAIR_TIMEOUT_SECONDS=15.0`) | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v2` (esquema wire `_FidelityAuditOutput` con `violations` y `unsupported_claims_preview`) | OK |
| **`temporary_unavailable` / timeouts** | **`0 / 19`** (bajó desde `14 / 19` en Corrida 3) | **OK** |
| **`rules_rag_fidelity_parse_error`** | `6` en intento 1 (todos recuperados en reparación) | ⚠️ |
| **`no_data_cutoff` en casos LLM** | **`17 / 17`** (`attempts=2`, `supported=false`) | **NO-GO** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **TC-A01** | `no_data_cutoff` | `2` | `1` | `0.50` | `103.2 s` | `1` / `1` |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.23 s` | `1` / `2` |
| **TC-A03** | `no_data_cutoff` | `2` | `3` | `1.00` | `102.7 s` | `1` / `1` |
| **TC-B01** | `no_data_cutoff` | `2` | `1` | `0.50` | `118.3 s` | `0` / `0` |
| **TC-B02** | `no_data_cutoff` | `2` | `3` | `0.50` | `157.9 s` | `0` / `0` |
| **TC-B03** | `no_data_cutoff` | `2` | `3` | `0.58` | `92.5 s` | `0` / `0` |
| **TC-B04** | `no_data_cutoff` | `2` | `1` | `1.00` | `55.6 s` | `0` / `0` |
| **TC-C01** | `no_data_cutoff` | `2` | `2` | `0.50` | `148.6 s` | `0` / `0` |
| **TC-C02** | `no_data_cutoff` | `2` | `3` | `0.50` | `94.9 s` | `0` / `0` |
| **TC-C03** | `llm_generated` (determinista) | `1` | `0` | `0.90` | `1.14 s` | `2` / `2` |
| **TC-D01** | `no_data_cutoff` | `2` | `1` | `0.75` | `77.3 s` | `0` / `0` |
| **TC-D02** | `no_data_cutoff` | `2` | `3` | `1.00` | `136.8 s` | `0` / `0` |
| **TC-D03** | `no_data_cutoff` | `2` | `3` | `1.00` | `115.8 s` | `0` / `0` |
| **TC-E01** | `no_data_cutoff` | `2` | `3` | `0.83` | `83.3 s` | `0` / `0` |
| **TC-E02** | `no_data_cutoff` | `2` | `3` | `0.70` | `91.8 s` | `0` / `0` |
| **TC-E03** | `no_data_cutoff` | `2` | `3` | `0.83` | `89.7 s` | `0` / `0` |
| **TC-F01** | `no_data_cutoff` | `2` | `1` | `0.50` | `54.3 s` | `0` / `0` |
| **TC-F02** | `no_data_cutoff` | `2` | `3` | `0.50` | `114.5 s` | `0` / `0` |
| **TC-F03** | `no_data_cutoff` | `2` | `3` | `0.50` | `65.0 s` | `0` / `0` |

*Veredicto global:* **Bloqueado (NO-GO)** — **`0/19`** `temporary_unavailable`, pero **`17/17`** casos verificados por LLM terminaron en `no_data_cutoff` por falsos positivos sistémicos de `qwen3:4b-q4km` en `fidelity_verify`.

---

## 3. Inspección de `unsupported_claims_preview` en los 5 casos objetivo

| Caso | `claim` reportado por el verificador | `reason` reportado por el verificador | Diagnóstico |
| :--- | :--- | :--- | :--- |
| **TC-B02** | *"No pierdes el recurso ni activas el CD si el conjuro es interrumpido"* (y variantes) | Cita *Silenciado / Interrumpido* y la *Guía de Creación y Balance de Hechizos v1.0* diciendo que sí afecta recurso/CD. | **Falso positivo / confusión de regla:** la regla correcta de lanzamiento prolongado interrumpido es no gastar recurso ni activar CD. |
| **TC-B03** | *"El movimiento base de 20 m no se duplica ni se reemplaza por el desplazamiento duplicado"* / *"forma de lobo..."* | Contrasta contra fragmentos de *desplazamiento duplicado* (40 m a cuatro patas). | **Fallo de recuperación:** se recuperaron chunks irrelevantes (*desplazamiento duplicado*) en vez de la regla de movimiento forzado / `1` natural = `0 m`. |
| **TC-C01** | *"Un hechizo con M=4 y 1 acción viola la regla de limitación de acciones según la carga de dados"* | *"La evidencia establece que hechizos con M=4 o M=5 requieren obligatoriamente 2 o 3 acciones. Un hechizo de 1 acción con M=4 es incompatible..."* | **Falso positivo auto-contradictorio:** el verificador confirmó la afirmación como verdadera dentro de `reason`, pero la colocó en `violations`. |
| **TC-D03** | *"La runa propuesta no es compatible con el Tipo 1"* / *"incluye efectos no presentes en el Tipo 1"* / *"no se ajusta a los parámetros del Tipo 1"* | *"El Tipo 1 según la evidencia tiene CD 8, 1 acción, 0 recurso, cooldown 1 turno y IPB 1. La runa propuesta no cumple estos requisitos."* | **Falso positivo auto-contradictorio:** el borrador rechazó correctamente la runa ilegal y el verificador metió el propio rechazo en `violations`. |
| **TC-F02** | *"La regla de emboscadas y ataques por sorpresa en v1.0 tiene una revisión directa en v1.2/v2.0"* | *"La evidencia muestra que la versión v1.2 no menciona modificaciones específicas sobre este mecanismo..."* | **Rechazo legítimo sobre chunks no emparejados:** el borrador forzó una comparativa entre v1.0 (emboscadas) y v1.2 (carga de dados). |

### Patrón sistémico confirmado en otros casos
El mismo falso positivo auto-contradictorio apareció en **`TC-B01`** (*Aturdimiento por Iniciativa*), **`TC-B04`** (*"No entra en CD"*), **`TC-D02`** (*CD Defensiva = total de Imbución*) y **`TC-A01`** (rechazo de abstención honesta *"No se especifica en la evidencia..."*).
En todos los casos de `rules_rag_fidelity_parse_error` (`6`), `qwen3:4b-q4km` devolvió `claim`/`reason` sueltos en el nivel raíz en vez de envolverlos dentro de `violations` (todos recuperados en reparación).

---

## 4. Conclusión

- **Qué SÍ resolvió el fix de C3:** eliminó por completo `temporary_unavailable`, `inference_timeout` e `invalid_structured_output` (`14/19` → `0/19`).
- **Por qué sigue en NO-GO:** `qwen3:4b-q4km` no entiende el contrato de `violations` como *"lista vacía salvo contradicción factual"* — lo usa como lista de afirmaciones auditadas, incluso cuando su propio `reason` confirma que el borrador es correcto. El bug **no** debe cerrarse como `verified`.
