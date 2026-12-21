# Bug Fix: Limpieza de formato Markdown/LaTeX en respuestas de Discord

- **Slug**: discord-markdown-format
- **Fixed**: 2026-12-21T12:12:35+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicó la corrección en dos capas propuesta en el assessment: prevención en origen actualizando los prompts del agente para prohibir LaTeX y tablas Markdown y limitar la profundidad de listas a 2–3 niveles, y normalización determinista en Discord mediante `dmai_discord.formatter.format_for_discord` invocada en `DMAIDiscordBot._dispatch_authorized_query` antes de persistir en el historial y dividir mensajes.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Reemplazada la instrucción de tablas Markdown en `GENERATION_SYSTEM_PROMPT` por prohibición explícita de LaTeX y tablas GFM, y límite de 2–3 niveles en listas anidadas. |
| `agent/src/dmai_agent/graph/prompts.py` | modified | Añadida sección `## Formato para Discord` en `ANTI_CONTAMINATION_SYSTEM_PROMPT` prohibiendo LaTeX y tablas Markdown y fijando profundidad máxima de 2–3 niveles. |
| `discord/src/dmai_discord/formatter.py` | added | Nuevo normalizador determinista `format_for_discord(text)` que limpia LaTeX (fuera de código y preservando moneda `$`), convierte tablas GFM a listas legibles y acota la profundidad de listas a 3 niveles (0 / 2 / 4 espacios). |
| `discord/src/dmai_discord/bot.py` | modified | Invoca `format_for_discord(response_text).strip()` tras eliminar `"Fuentes del manual:"`, antes de guardar en `history_store` y llamar a `split_discord_message`. |
| `discord/tests/unit/test_formatter.py` | added | Tests unitarios cubriendo los casos exactos de LaTeX del reporte, preservación de moneda y bloques de código, conversión de tablas de 1 y varias filas (con `\|` y celdas vacías) y límite de profundidad de listas. |
| `discord/tests/integration/test_bot_handlers.py` | modified | Añadido test de integración verificando que `_dispatch_authorized_query` entrega texto limpio sin LaTeX, sin tablas GFM y con listas acotadas. |
| `agent/tests/unit/test_rules_rag_contracts.py` | modified | Añadido test unitario verificando las restricciones anti-LaTeX, anti-tablas y profundidad máxima de listas en `GENERATION_SYSTEM_PROMPT` y `ANTI_CONTAMINATION_SYSTEM_PROMPT`. |

## Diff Highlights (optional)

- `discord/src/dmai_discord/bot.py`:
  ```python
  if "Fuentes del manual:" in response_text:
      response_text = response_text.split("Fuentes del manual:", 1)[0].rstrip()
  response_text = format_for_discord(response_text).strip()
  if not response_text:
  ```
- `discord/src/dmai_discord/formatter.py`:
  - `INLINE_MATH_RE = re.compile(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$(?!\d)")` junto con `_looks_like_inline_latex` evita falsos positivos en precios como `"cuesta $50"` o `"cuesta $10 o $20"`.
  - Las tablas de 1 fila se convierten a líneas `- **Columna:** valor`; las de varias filas se convierten a `- **<Primera columna>**` con sub-viñeta compacta `  - **Col:** val · ...` (profundidad ≤ 2).
  - Las listas anidadas usan un stack de indentaciones relativas para normalizar tanto listas de 2 como de 4 espacios por nivel a `0 / 2 / 4` espacios máximo.

## Tests Added or Updated

- `discord/tests/unit/test_formatter.py::test_format_for_discord_strips_latex` — verifica todos los casos exactos del reporte (`$0\text{ PV}$`, `$0$ Espíritu`, `$ 30 \times 20\text{ c} = 600\text{ c} $`, `$20\text{ c}$`, `$6\text{ p}$`) y comandos matemáticos adicionales (`\frac`, `\leq`, `\geq`, `\neq`, `\div`, `\pm`, `\cdot`, `\mathrm`, `\mathbf`).
- `discord/tests/unit/test_formatter.py::test_format_for_discord_preserves_currency_and_code` — protege importes de moneda (`$50`, `$10 o $20`), código en línea y bloques ```` ``` ````.
- `discord/tests/unit/test_formatter.py::test_format_for_discord_converts_single_row_table` — valida la conversión de tablas de una sola fila (tipo `format_single_spell`).
- `discord/tests/unit/test_formatter.py::test_format_for_discord_converts_multi_row_table_with_escaped_pipe_and_empty_cell` — valida tablas multi-fila con `\|` escapado y celdas vacías.
- `discord/tests/unit/test_formatter.py::test_format_for_discord_clamps_list_nesting_to_three_levels` — comprueba que listas de 5 niveles con indentación de 2 espacios se acotan a 3 niveles (0 / 2 / 4 espacios).
- `discord/tests/unit/test_formatter.py::test_format_for_discord_clamps_four_space_indented_lists` — comprueba que listas con indentación de 4 espacios por nivel también se normalizan a 0 / 2 / 4 espacios máximo.
- `discord/tests/integration/test_bot_handlers.py::test_dispatch_authorized_query_formats_latex_tables_and_lists_for_discord` — verifica de extremo a extremo el formateo en `_dispatch_authorized_query`.
- `agent/tests/unit/test_rules_rag_contracts.py::test_prompts_prohibit_latex_and_markdown_tables_and_cap_list_depth` — verifica que ambos prompts prohíben LaTeX y tablas Markdown y fijan el límite de 2–3 niveles.

## Local Verification

- Commands run:
  - `discord\.venv\Scripts\python.exe -m pytest discord\tests\unit\test_formatter.py discord\tests\unit\test_splitter.py discord\tests\integration\test_bot_handlers.py -v` → **36 passed**
  - `agent\.venv\Scripts\python.exe -m pytest agent\tests\unit\test_rules_rag_contracts.py -v` → **30 passed** (17 warnings de `langsmith` por deprecación en Python 3.16)
- Manual checks: ninguno adicional.

## Deviations from Assessment

Ninguna. Se siguieron los valores por defecto propuestos en el assessment: mantener `agent/src/dmai_agent/graph/spell_formatter.py` sin cambios para no afectar el renderizado del Backoffice web, y fijar el límite de listas anidadas en 3 niveles (0 / 2 / 4 espacios) en el normalizador de Discord.

## Follow-ups

- Si en el futuro el Backoffice web también deja de renderizar tablas GFM o se desea unificar el formato de hechizos entre canales, valorar actualizar `agent/src/dmai_agent/graph/spell_formatter.py`.
- Ejecutar `/speckit-bug-test slug=discord-markdown-format` para la validación final.
