# Bug Assessment: Limpieza de formato Markdown/LaTeX en respuestas de Discord

- **Slug**: `discord-markdown-format`
- **Created**: `2026-12-21`
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

> Las respuestas del modelo ya se ajustan correctamente a las reglas, sin alucinaciones, sin embargo los formatos en discord no se ven limpios.
> Texto como `"$0\text{ PV}$"`, `"$0$ Espíritu"`, `"$ 30 \times 20\text{ c} = 600\text{ c} $, y como $100\text{ c} = 1\text{ p}$, entonces $600\text{ c} = 6\text{ p}$."`, `"$20\text{ c}$"`, `"$6\text{ p}$"`, etc,
> O la construcción de tablas como en MarkDown no son funcionales en el chat de Discord. Hay que adaptar las linas a un estándar aceptable y human-readable para las respuestas.
>
> Listas: Usar identación con un maximo deep de 2-3.

## Symptom

Las respuestas entregadas en el chat de Discord son fieles a las reglas, pero muestran sintaxis LaTeX en bruto (`$0\text{ PV}$`, `$0$ Espíritu`, `$ 30 \times 20\text{ c} = 600\text{ c} $`, `$20\text{ c}$`, `$6\text{ p}$`), tablas Markdown/GFM con tuberías (`| ... |`) que Discord no renderiza, y listas sin un límite explícito de profundidad de indentación. Se espera texto limpio, legible y nativo de Discord: fórmulas en texto plano (`0 PV`, `0 Espíritu`, `30 × 20 c = 600 c`), tablas convertidas a listas/campos legibles y listas anidadas con indentación máxima de 2–3 niveles.

## Reproduction

1. Enviar una consulta de reglas en un hilo privado o DM del bot de Discord que involucre costes, conversiones monetarias o cantidades (p. ej., precios en cobre/plata o costes de PV/Espíritu) y esperar la respuesta del LLM.
   - Observar que el modelo puede emitir expresiones LaTeX (`$...$`, `\text{...}`, `\times`) que Discord muestra literalmente sin renderizar.
2. Enviar una consulta comparativa de reglas o consultar un hechizo/lista de hechizos (p. ej., `"Escudo de Tierra"` o `"hechizos de escudo"`).
   - Observar que las tablas Markdown (`| Col | ... |` y `| --- | ... |`) generadas por el LLM o por `spell_formatter.py` aparecen como texto crudo con barras verticales en Discord.
3. Realizar una consulta cuya respuesta incluya listas jerárquicas.
   - Observar que no hay regla de prompt ni normalizador que limite la profundidad de indentación a 2–3 niveles.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/prompts.py:36` — Indica `"bajar a números o tablas"` en la voz del asistente, favoreciendo que el modelo estructure datos en tablas.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:51-53` — Sección `## Formato y longitud` instruye explícitamente `"Usa tablas Markdown compactas solo cuando compares opciones, rangos, escalas o niveles."` y no prohíbe LaTeX (`$...$`, `$$...$$`, `\text{...}`, `\times`) ni fija profundidad máxima de listas (2–3 niveles).
- `agent/src/dmai_agent/graph/prompts.py:39` — Menciona `"antes de pasar a números o tablas"` sin prohibir sintaxis LaTeX ni tablas GFM ni acotar la indentación de listas.
- `agent/src/dmai_agent/graph/spell_formatter.py:124-149` — `format_single_spell` genera determinísticamente una tabla GFM (`| Ranuras | Coste (...) | ... |` con separador `| :---: | ... |`).
- `agent/src/dmai_agent/graph/spell_formatter.py:152-172` — `format_spell_list` genera determinísticamente una tabla GFM (`| Hechizo | Tipo | Categoría | Coste | Utilidad |` con separador `| --- | ... |`).
- `discord/src/dmai_discord/bot.py:451-479` — `_dispatch_authorized_query` solo elimina `"Fuentes del manual:"`, guarda el texto tal cual y lo envía a `split_discord_message` sin aplicar ningún sanitizador/adaptador de formato para Discord.
- `discord/src/dmai_discord/splitter.py:8-63` y `discord/src/dmai_discord/splitter.py:116-197` — El splitter preserva y repite cabeceras de tablas GFM (`| ... |`) asumiendo que se enviarán como tablas Markdown en Discord.

## Root Cause Hypothesis

Confianza: **alta**. El problema tiene dos causas convergentes en la capa de generación y en la capa de entrega a Discord:

1. **Prompts y formateador determinista orientados a GFM sin restricciones anti-LaTeX ni de listas**: `GENERATION_SYSTEM_PROMPT` (`rules_rag/prompts.py:53`) pide explícitamente tablas Markdown, `ANTI_CONTAMINATION_SYSTEM_PROMPT` (`prompts.py:39`) alude a tablas, y `spell_formatter.py` emite tablas GFM de forma determinista. Ningún prompt prohíbe LaTeX (`$...$`, `\text{...}`, `\times`), por lo que el LLM usa notación matemática estándar en Markdown que Discord no soporta, ni fija el límite de indentación de listas (profundidad máxima 2–3).
2. **Ausencia de normalización post-generación específica para Discord**: `dmai_discord/bot.py` entrega la respuesta directamente a `split_discord_message` (que incluso preserva tablas GFM) sin un formateador determinista que elimine delimitadores/comandos LaTeX, convierta tablas GFM a bloques legibles en chat y acote el anidamiento de listas a 2–3 niveles.

## Proposed Remediation

**Preferred**: Aplicar una corrección en dos capas (prevención en origen + normalización determinista en Discord):

1. **Actualizar los prompts del agente** (`agent/src/dmai_agent/graph/rules_rag/prompts.py` y `agent/src/dmai_agent/graph/prompts.py`):
   - Prohibir explícitamente cualquier sintaxis LaTeX (`$...$`, `$$...$$`, `\text{...}`, `\times`, `\frac`, etc.) e indicar escribir cifras y operaciones en texto plano (p. ej., `0 PV`, `0 Espíritu`, `30 × 20 c = 600 c`).
   - Reemplazar la instrucción de usar tablas Markdown por listas limpias o pares clave-valor legibles para Discord.
   - Indicar que las listas anidadas deben usar indentación de 2 espacios por nivel con una profundidad máxima de 2–3 niveles.
2. **Crear un normalizador determinista de formato para Discord** (nuevo módulo `discord/src/dmai_discord/formatter.py`, invocado en `discord/src/dmai_discord/bot.py` antes de `split_discord_message`):
   - **Limpieza de LaTeX** (fuera de bloques de código ```` ``` ```` y `` ` ``): convertir `$$...$$` y `$...$` preservando contenido legible; reemplazar `\text{...}`/`\mathrm{...}`/`\mathbf{...}` por su texto interno, `\times` por `×`, `\div` por `÷`, `\leq`/`\le` por `≤`, `\geq`/`\ge` por `≥`, `\neq`/`\ne` por `≠`, `\pm` por `±`, `\cdot` por `·`, colapsar espacios sobrantes dentro de la fórmula y mantener intactos los signos `$` que representen moneda (p. ej., `$100` sin `$` de cierre).
   - **Conversión de tablas GFM a listas legibles para Discord** (fuera de bloques de código ```` ``` ````): detectar cabecera + separador + filas y transformarlas en entradas estructuradas legibles.
     - Para tablas de una sola fila (como la ficha de `format_single_spell`): lista de pares `- **Columna:** valor`.
     - Para tablas de varias filas (como `format_spell_list` o comparativas): bloque por fila con la primera columna en negrita (`- **<Fila>**`) y las demás columnas como sub-viñetas o pares `·` compactos (respetando profundidad ≤ 2).
   - **Límite de profundidad de listas**: detectar marcadores de lista (`-`, `*`, `•`, `1.`) y acotar su indentación a un máximo de 3 niveles (p. ej., nivel 1 = 0 espacios, nivel 2 = 2 espacios, nivel 3 = 4 espacios), aplanando cualquier nivel ≥ 4 al nivel 3.
3. **Ajustar el flujo de `bot.py`** (`discord/src/dmai_discord/bot.py`):
   - Aplicar `format_for_discord(response_text)` antes de `split_discord_message(...)` (decidir en fix si se persiste en `history_store` el texto ya formateado o el original; se recomienda formatear antes de dividir y enviar, manteniendo el historial limpio o sin LaTeX).
   - Mantener intacta la compatibilidad de `split_discord_message` con sus tests existentes en `discord/tests/unit/test_splitter.py` (o conservar soporte de tablas en `splitter.py` como salvaguarda para llamadas directas).

**Alternatives**:
- **Cambiar también `agent/src/dmai_agent/graph/spell_formatter.py` para no emitir tablas GFM**: simplificaría las respuestas de hechizos desde el backend y beneficiaría cualquier canal de texto plano, pero cambiaría el contrato visual actual del Backoffice web (si este renderiza tablas GFM). Trade-off: menor duplicación frente a posible regresión visual en Backoffice.
- **Solo cambiar prompts sin normalizador en Discord**: esfuerzo mínimo, pero los modelos locales pequeños pueden seguir emitiendo `$...$` o tablas GFM ocasionalmente, y no corrige `spell_formatter.py`. Trade-off: solución frágil frente a la defensa en profundidad recomendada.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/prompts.py`
- `discord/src/dmai_discord/formatter.py` (nuevo)
- `discord/src/dmai_discord/bot.py`
- `discord/tests/unit/test_formatter.py` (nuevo)
- `discord/tests/integration/test_bot_handlers.py`

**Tests to add or update**:
- Tests unitarios del normalizador LaTeX con los casos exactos del reporte:
  - `"$0\\text{ PV}$"` → `"0 PV"`
  - `"$0$ Espíritu"` → `"0 Espíritu"`
  - `"$ 30 \\times 20\\text{ c} = 600\\text{ c} $, y como $100\\text{ c} = 1\\text{ p}$, entonces $600\\text{ c} = 6\\text{ p}$."` → `"30 × 20 c = 600 c, y como 100 c = 1 p, entonces 600 c = 6 p."`
  - `"$20\\text{ c}$"` → `"20 c"`
  - `"$6\\text{ p}$"` → `"6 p"`
  - No alterar bloques de código ```` ``` ```` ni importes de moneda como `"cuesta $50"`.
- Tests unitarios de conversión de tablas GFM:
  - Tabla de 1 fila (`format_single_spell`) → lista de `- **Columna:** valor` sin `|`.
  - Tabla multi-fila (`format_spell_list` y comparativa de reglas) → ítems legibles sin líneas `| --- |`.
  - Valores con `\|` escapado y celdas vacías manejados limpiamente.
- Tests unitarios de profundidad máxima de listas:
  - Listas con 4–5 niveles de indentación se acotan a máximo 3 niveles (0 / 2 / 4 espacios).
- Test de integración en `discord/tests/integration/test_bot_handlers.py` verificando que `_dispatch_authorized_query` envía texto limpio sin LaTeX ni tablas GFM al canal de Discord.
- Test de prompt (o aserción en tests de `rules_rag`) confirmando que `GENERATION_SYSTEM_PROMPT` y `ANTI_CONTAMINATION_SYSTEM_PROMPT` prohíben LaTeX y tablas Markdown y limitan la profundidad de listas.

## Risks & Considerations

- **Falsos positivos con el signo `$`**: un regex ingenuo podría eliminar precios reales (p. ej., `"cuesta $10 o $20"`). La limpieza debe emparejar pares `$...$` válidos (sin saltos de línea ni apariencia de importes sueltos) o expresiones con comandos LaTeX (`\text`, `\times`, etc.).
- **Backoffice web vs Discord**: mantener `spell_formatter.py` con tablas GFM y convertir en `dmai_discord` evita alterar la UI del Backoffice. Si el Backoffice también sufre con LaTeX, actualizar los prompts resuelve la causa raíz en ambos canales.
- **Límite de 2000 caracteres de Discord**: convertir una tabla compacta de muchas filas en listas con etiquetas repetidas puede aumentar ligeramente la longitud del mensaje; `split_discord_message` ya divide en bloques `<= 2000`, y en `formatter.py` conviene usar formato compacto en una línea para tablas multi-fila cuando proceda.
- **Fidelidad del contenido**: la transformación de formato nunca debe alterar cifras, nombres, unidades ni el significado de las reglas; solo cambia la sintaxis de presentación.

## Open Questions

- [NEEDS CLARIFICATION: ¿Se desea mantener las tablas GFM en `agent/src/dmai_agent/graph/spell_formatter.py` para el Backoffice web (convirtiéndolas solo en `dmai_discord`), o cambiar también `spell_formatter.py` a listas legibles para todos los canales?]
- [NEEDS CLARIFICATION: Para listas anidadas, ¿el límite estricto debe ser 2 o 3 niveles? El reporte indica `"maximo deep de 2-3"`; la propuesta asume máximo 3 niveles (indentación 0 / 2 / 4 espacios).]
