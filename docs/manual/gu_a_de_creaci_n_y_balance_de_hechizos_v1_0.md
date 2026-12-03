# Guía de Creación y Balance de Hechizos (Versión 1.0)
**Sistema de Calibración por Índice de Poder Bruto (IPB) y Carga de Dados**

Esta guía establece el marco matemático, estructural y de diseño para crear, adaptar y auditar hechizos dentro del sistema. Partiendo de los fundamentos de `regla-balance-hechizos.md`, esta versión **desvincula los hechizos del límite de un único dado**, permitiendo diseñar conjuros con múltiples dados (ej. $2d4$, $3d6$, $4d8$, $6d8$) mientras se mantiene un equilibrio estricto frente a los puntos de vida, reservas de recursos y ranuras de los personajes.

---

## 1. Filosofía y Principios de Diseño

1. **Postulado de Escalado por Volumen (Más Dados = Mayor Categoría):** Un hechizo no está limitado a lanzar un solo dado. Sin embargo, multiplicar la cantidad o el tamaño de los dados eleva su letalidad real y su capacidad de eliminar objetivos de un solo impacto (un personaje *Normal* inicia con $20\text{ PV}$). A mayor volumen de dados, mayor será su **Factor de Magnitud ($M$)**, escalando obligatoriamente su categoría (*Truco $\rightarrow$ Rápido $\rightarrow$ Básico $\rightarrow$ Potente $\rightarrow$ Cataclismo*), su coste de recurso, acciones y ranuras.
2. **Postulado de Disociación de Beneficio:** Que un efecto sea narrativamente útil (abrir cerraduras, leer mentes, purificar venenos, teletransportarse fuera de combate) no lo convierte en un arma de guerra. La utilidad pura no altera el daño por turno y no debe gravarse con costes prohibitivos de Maná, Espíritu, Cordura ni ranuras.
3. **Postulado de Simplicidad Poderosa:** Un conjuro mono-objetivo directo y sin efectos secundarios complejos puede concentrar una buena cantidad de dados de daño sin verse penalizado con tiempos de lanzamiento prolongados de 3 acciones.
4. **Coherencia de Universo (WoW):** Todo hechizo creado debe responder a una rama mágica oficial y respetar la identidad temática de *World of Warcraft* (priorizando adaptaciones de WoW, seguidas de D&D/Pathfinder re-tematizados o invenciones fieles al lore).

---

## 2. Ecosistema de Recursos y Techos del Sistema

Antes de asignar números a un conjuro, el diseñador debe tener presentes los límites matemáticos de la ficha de personaje:

* **Salud Base:** Un personaje *Novato* posee **$15\text{ PV}$** y un *Normal* posee **$20\text{ PV}$** (+1 por punto de Constitución). Un hechizo de $6d8$ (promedio $27$ de daño) tiene capacidad de abatir de un solo golpe a un aventurero estándar; por ello, dichas cargas deben reservarse para categorías altas.
* **Ranuras de Aprendizaje:** Un *Novato* dispone de **2 ranuras** y un *Normal* de **5 ranuras**. Un hechizo que cueste 4 o 5 ranuras monopoliza casi toda la capacidad mágica del personaje.
* **Economía de Acciones:** Cada turno otorga **2 acciones ofensivas** (más acciones adicionales). Los hechizos de **3 acciones** utilizan la regla de *Lanzamiento Prolongado* (1 acción en el turno actual y se completan al inicio del siguiente turno, con riesgo de interrupción al recibir daño).
* **Recursos por Rama Mágica:**
  * **Maná (Inteligencia — Arcano, Vil, Naturaleza, Nigromancia):** Base 5 (*Novato*) o 10 (*Normal*) +1 por punto de INT. Regenera $1d4 + \text{Reg. Maná}$ si no se lanzan hechizos en el turno. A $0\text{ Maná}$, permite lanzar usando **Puntos de Vida** (*Fatiga Mágica*).
  * **Espíritu (Voluntad — Fe, Elemental, Chi):** Base 5 (*Novato*) o 10 (*Normal*) +1 por punto de VOL. **No regenera pasivamente** en combate ni permite quemar vida; requiere meditación/oración ($1d20\text{ VOL} + \text{Talento}$ para recuperar $1d4 + \text{Talento}$).
  * **Cordura (Inteligencia/Voluntad — Sombras y Vacío):** Reserva fija de **100 puntos** (no regenera pasivamente; llegar a $0$ supone la locura permanente o "muerte mental"). Debido a que el techo inicial es mayor pero el desgaste es acumulativo y punitivo (pifias duplican el coste), los costes de Cordura escalan de forma específica.

---

## 3. Cálculo del Índice de Poder Bruto ($IPB$)

Para determinar la categoría exacta y los costes de un nuevo hechizo, se aplica la fórmula universal:

$$IPB = M + AC + N$$

Donde:
* **$M$:** Factor de Magnitud (Carga de Dados, Sanación o Mitigación).
* **$AC$:** Factor de Área y Control.
* **$N$:** Factor de Naturaleza y Complejidad del Lanzamiento.

### A. Factor de Magnitud ($M$) — Sistema Multidado
Para evaluar cualquier combinación de dados (ej. $1d6$, $3d4$, $2d8$, $6d8$), se calcula su **Promedio Matemático** (o su impacto equivalente en escudo/sanación). A mayor promedio de dados, mayor puntuación de $M$:

| Puntos ($M$) | Nivel de Magnitud | Rango de Promedio | Ejemplos de Combinaciones de Dados | Equivalencia Defensiva / Curativa |
| :---: | :--- | :---: | :--- | :--- |
| **0** | Nula | $0$ | Sin dados de daño ni sanación (utilidad pura, información). | Sin mitigación directa. |
| **1** | Menor | $2.5 - 4.5$ | $1d4$, $1d6$, $2d4$ (bajo) | Escudo o cura leve ($1d4$ / $1d6$). |
| **2** | Moderada | $5.0 - 8.5$ | $2d4$, $1d8$, $1d10$, $2d6$, $3d4$ | Escudo o cura táctica ($2d4$ / $2d6$). |
| **3** | Alta | $9.0 - 13.5$ | $2d8$, $3d6$, $4d4$, $2d10$, $3d8$ (bajo) | Escudo robusto o cura sólida ($2d8$ / $3d6$). |
| **4** | Crítica | $14.0 - 20.0$ | $3d8$, $4d6$, $3d10$, $5d6$, $4d8$ | Escudo mayor o sanación de emergencia ($4d6$ / $3d8$). |
| **5** | Catastrófica | $20.5 - 28.0$ | $4d10$, $5d8$, $6d6$, $6d8$ | Inmunidad temporal (ej. *Escudo Divino*, *Bloque de Hielo*). |
| **6+** | Apocalíptica | $> 28.0$ | $6d10$, $8d8$, $10d6$ o superior | Resurrección en combate o mitigación grupal absoluta. |

> **Regla de Concentración de Dados (Burst vs. DoT):**
> * Si el hechizo inflige todo su daño de forma **instantánea** (un solo impacto), utiliza el valor de $M$ de la tabla anterior.
> * Si el daño se reparte a lo largo de varios turnos (**DoT / Canalizado**), suma todos los dados totales que infligirá durante su duración completa y **resta 1 punto a $M$** (mínimo $1$), ya que el objetivo tiene margen para curarse o disipar el efecto.
> * **Bonificador de Talento:** El modificador plano del talento mágico (ej. $+ \text{Arcano}$ o $+ \text{Fe}$) se suma **una sola vez** al resultado total de la tirada de dados, nunca por cada dado individual, para evitar inflaciones descontroladas.

### B. Factor de Área y Control ($AC$)
Evalúa a cuántos objetivos afecta el conjuro y qué capacidad tiene para alterar sus acciones o movimiento:

* **0 puntos (Mono-objetivo limpio):** Afecta a un único blanco sin aplicar estados alterados.
* **+1 punto (Táctico menor):** Afecta a un solo objetivo añadiendo un efecto leve (empuje de $2\text{m}$, ralentización de movimiento, desventaja puntual) o afecta a **2 objetivos cercanos**.
* **+2 puntos (Área local o Control blando):** Afecta a un área reducida (cono de $2-5\text{m}$, radio de $3-5\text{m}$ / hasta $3-4$ objetivos) o aplica control blando/moderado (*Derribado*, *Cegado*, *Inmovilizado/Agarrado*, *Silenciado* por $1-2$ turnos).
* **+3 puntos (Área masiva o Control duro):** Afecta a un área extensa ($10\text{m}$ o más / todos los enemigos en escena) o aplica incapacidad total (*Aturdido*, *Alteración Mental / Miedo*, *Polimorfia*, *Congelado*).

### C. Factor de Naturaleza del Lanzamiento ($N$)
Ajusta el índice según el contexto operativo y la complejidad mecánica del conjuro:

* **-2 puntos (Ritual / Utilidad Fuera de Combate):** Conjuros diseñados para exploración, investigación o logística (tiempo de lanzamiento superior a 10 minutos o efectos sin aplicación directa en el turno de combate).
* **0 puntos (Estándar / Directo):** Efecto limpio que se resuelve en el instante o mediante una mecánica única.
* **+1 punto (Multiefecto / Persistente):** El hechizo combina daño directo con efectos persistentes en el tiempo (ej. aplica *Incendiado* o *Putrefacción* durante $3+$ turnos), crea zonas de terreno adverso o exige tiradas múltiples complejas.
* **+1 punto (Reactivo en Defensa):** El conjuro posee la etiqueta *"Puede usarse en defensa"*, permitiendo interrumpir un ataque enemigo fuera de turno (solo aplicable a categorías *Rápido* o *Básico*).

---

## 4. Matriz Maestra de Escalonamiento

Una vez obtenido el **IPB total**, consulta la siguiente tabla vinculante para asignar automáticamente la categoría y los parámetros reglamentarios del hechizo:

| Rango IPB | Categoría | Coste Maná / Espíritu | Coste Cordura (Sombras) | Acciones Ofensivas | CD Base de Lanzamiento | Ranuras Requeridas | Enfriamiento (Cooldown) | Genera Ataque de Oportunidad |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **0 – 1** | **Truco** | **0** | **0** | 1 | 0 (Automático) | **1** | 1 turno | No |
| **2 – 3** | **Rápido** | **2 – 3** | **2 – 4** | 1 | 10 | **1 – 2** | 2 – 3 turnos | No |
| **4 – 5** | **Básico** | **4 – 6** | **5 – 8** | 1 – 2 | 12 | **2 – 3** | 4 – 5 turnos | Sí (si usa 2 acc.) |
| **6 – 7** | **Potente** | **7 – 9** | **9 – 14** | 2 | 15 | **3 – 4** | 6 – 7 turnos | Sí |
| **8+** | **Cataclismo** | **10 – 12** | **15 – 20+** | 3 (Prolongado) | 15 | **4 – 5** | 8+ turnos | Sí |

### Reglas Vinculantes de Calibración
1. **Regla de Oro del Enfriamiento:** El *Tiempo de Enfriamiento* debe ser **siempre estrictamente superior** a los *Turnos de Duración* del efecto generado (si un escudo o estado dura 2 turnos, su enfriamiento mínimo es 3 turnos). Esto impide bucles infinitos de inmunidad o control.
2. **Restricción de Trucos ($IPB\ 0-1$):** Los Trucos nunca pueden costar recursos, no pueden superar $1d6$ (o $2d4$ sin efectos) y **no pueden aplicar estados alterados severos ni buffs/debuffs prolongados** (máximo 1 turno de penalización menor como ralentizar movimiento levemente).
3. **Límite de Acciones según Carga de Dados:**
   * Un hechizo de **1 acción** no puede tener un Factor de Magnitud superior a **$M = 3$** (ej. máximo $2d8$ o $3d6$ mono-objetivo).
   * Cualquier hechizo que alcance **$M = 4$ o $M = 5$** (como $4d6$, $4d8$ o $6d8$) requiere obligatoriamente **2 o 3 acciones**, representando el tiempo de canalización necesario para reunir tal cantidad de energía.
4. **Compensación por Eficiencia:** Si un diseñador desea reducir en 1 el coste de acciones de un hechizo (ej. hacer un hechizo *Básico* de 1 acción en lugar de 2) o aumentar su alcance estándar ($30\text{m}$), debe compensarlo incrementando en **+1 su coste de Ranuras** o **+1 su Enfriamiento**.

---

## 5. Flujo de Trabajo Paso a Paso para Crear un Hechizo

Sigue este procedimiento ordenado cada vez que incorpores un nuevo conjuro al sistema:

1. **Paso 1 — Concepto y Rama Mágica:** Define el nombre, la escuela/rama (*Arcano, Vil, Naturaleza, Sombras, Nigromancia, Fe, Elemental o Chi*), su utilidad (*Ofensiva, Defensiva, Soporte, Sanación o Utilidad*) y la mecánica narrativa.
2. **Paso 2 — Definición de Dados y Efectos:** Elige la combinación de dados acorde a la fantasía del conjuro (ej. $1d6$ para un dardo veloz, $3d4$ para una lluvia de proyectiles múltiples, $6d8$ para una detonación devastadora) y decide si afecta a un área o aplica algún estado oficial de la *Guía Oficial de Estados Alterados v1.0*.
3. **Paso 3 — Cálculo del IPB:**
   * Calcula el promedio de los dados para obtener **$M$**.
   * Suma **$AC$** según objetivos afectados y estados aplicados.
   * Suma o resta **$N$** según si es ritual ($-2$), directo ($0$) o multiefecto/defensivo ($+1$).
4. **Paso 4 — Asignación en la Matriz:** Ubica el resultado del $IPB$ en la Matriz Maestra para extraer su Categoría (*Truco* a *Cataclismo*), Coste de Recurso, Acciones, Ranuras y Enfriamiento.
5. **Paso 5 — Auditoría de Seguridad (Checklist):**
   * *¿Supera el enfriamiento a la duración en turnos?*
   * *¿Si inflige más de $14$ de daño promedio ($M \ge 4$), exige al menos 2 acciones y 3 ranuras?*
   * *¿Si es un ritual fuera de combate ($M = 0, N = -2$), cuesta entre $0$ y $3$ de recurso y máximo $1-2$ ranuras?*

---

## 6. Ejemplos Prácticos de Calibración Multidado

Para ilustrar cómo el nuevo sistema de carga de dados clasifica automáticamente los hechizos:

### Ejemplo 1: *Misiles Arcanos* (Multidado Ligero)
* **Concepto:** Lanzas 3 proyectiles de energía arcana pura que impactan infaliblemente a un objetivo ($3d4 + \text{Arcano}$). Sin área ni estados.
* **Cálculo:**
  * Promedio de $3d4 = 7.5 \rightarrow \mathbf{M = 2}$ (Moderado).
  * Objetivo único sin control $\rightarrow \mathbf{AC = 0}$.
  * Mecánica limpia y directa $\rightarrow \mathbf{N = 0}$.
  * **$\text{IPB Total} = 2 + 0 + 0 = \mathbf{2}$**.
* **Resultado:** Se cataloga como hechizo **Rápido** (Coste: $2-3$ Maná, $1$ acción, $1$ ranura, Enfriamiento $2$ turnos).

### Ejemplo 2: *Ráfaga de Lava Concentrada* (Impacto Pesado Mono-objetivo)
* **Concepto:** Arrojas un torrente de magma fundido contra un solo enemigo, infligiendo $3d8 + \text{Conexión Elemental}$ de daño de Fuego directo.
* **Cálculo:**
  * Promedio de $3d8 = 13.5 \rightarrow \mathbf{M = 3}$ (Alto, al límite superior).
  * Objetivo único sin control $\rightarrow \mathbf{AC = 0}$.
  * Impacto directo simple $\rightarrow \mathbf{N = 0}$.
  * **$\text{IPB Total} = 3 + 0 + 0 = \mathbf{3}$** (ajustado a **4** por tocar el techo de $M=3$).
* **Resultado:** Se cataloga como hechizo **Básico** (Coste: $4-5$ Espíritu, $1-2$ acciones, $2$ ranuras, Enfriamiento $4$ turnos).

### Ejemplo 3: *Deflagración del Vacío / Pira Solar* (Carga Masiva de $6d8$)
* **Concepto:** Concentras energía catastrófica para detonar a un objetivo y a los enemigos en $3\text{m}$, infligiendo $6d8 + \text{Talento}$ de daño y aplicándoles *Incendiado*.
* **Cálculo:**
  * Promedio de $6d8 = 27.0 \rightarrow \mathbf{M = 5}$ (Catastrófico).
  * Área local de $3\text{m}$ $\rightarrow \mathbf{AC = 2}$.
  * Efecto persistente secundario (*Incendiado*) $\rightarrow \mathbf{N = +1}$.
  * **$\text{IPB Total} = 5 + 2 + 1 = \mathbf{8}$**.
* **Resultado:** Se cataloga como hechizo **Cataclismo** (Coste: $11-12$ Maná o $18$ Cordura, $3$ acciones —Lanzamiento Prolongado—, $4-5$ ranuras, Enfriamiento $8-9$ turnos).

### Ejemplo 4: *Ojo de Kilrogg / Visión Remota* (Utilidad pura)
* **Concepto:** Creas un ojo flotante invisible para explorar una mazmorra durante 10 minutos fuera de combate.
* **Cálculo:**
  * Sin daño ni curación $\rightarrow \mathbf{M = 0}$.
  * Sin impacto táctico de combate $\rightarrow \mathbf{AC = 0}$.
  * Ritual de exploración $\rightarrow \mathbf{N = -2}$.
  * **$\text{IPB Total} = 0 + 0 - 2 = -2$ (mínimo $\mathbf{0}$)**.
* **Resultado:** Se cataloga como **Truco / Utilidad Menor** (Coste: $0-1$ Maná, $1$ acción / ritual, $1$ ranura, Enfriamiento $1$ turno).