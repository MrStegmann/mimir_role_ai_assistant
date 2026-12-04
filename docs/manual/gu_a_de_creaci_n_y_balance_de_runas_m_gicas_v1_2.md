# 📜 Guía de Creación y Balance de Runas Mágicas (Versión 1.2)
**Manual de Diseño, Escalonamiento de Trazado, Calibración por IPB Multidado y Balance de Mesa**

Esta guía establece el estándar metodológico, narrativo y matemático para diseñar, escalar y auditar nuevas runas dentro del sistema **Gran Libro de las Cosas**. 

El manual integra las mecánicas físicas de la magia rúnica (soporte material, doble tirada de grabado e imbución, activación estática y evolución geométrica en 4 grados) con el motor matemático de calibración multidado del sistema, permitiendo crear glifos con cualquier combinación de dados (ej. $2\text{d}4$, $3\text{d}4$, $2\text{d}6$, $3\text{d}8$, $4\text{d}6$, $6\text{d}8$) manteniendo un equilibrio estricto frente a los puntos de vida ($15\text{ PV}$ *Novato* / $20\text{ PV}$ *Normal*), las reservas mágicas y la economía de acciones en combate.

---

## 1. Principios Fundamentales de Diseño y Balance

1. **Identidad Evolutiva y Regla de Sub-grabado:**
   * Toda runa se diseña como un **glifo escalable en 4 grados de complejidad (Tipo 1 a Tipo 4)** con un trazado geométrico acumulativo.
   * Quien domine un nivel superior puede sub-grabar versiones de tipos inferiores para ahorrar acciones o recurso mágico, aplicando exactamente los costes, tiempos y efectos del grado elegido.
2. **Postulado de Escalado por Volumen (Más Dados = Mayor Tipo):**
   * Una runa no está limitada a un único dado fijo. Cualquier combinación de dados es válida siempre que su **Promedio Matemático** determine su **Factor de Magnitud ($M$)** y, sumado a su área/control ($AC$) y naturaleza ($N$), encaje en el rango de **Índice de Poder Bruto ($\text{IPB}$)** de su Tipo.
3. **Postulado de Disociación de Beneficio (Utilidad Pura):**
   * Que una runa sea narrativamente útil (iluminar, detectar magia, amortiguar caídas, silenciar pasos) no la convierte en un arma letal. La utilidad pura ($M = 0$) no altera el daño por turno y debe mantenerse en costes bajos para no penalizar el juego creativo.
4. **Postulado de Simplicidad Poderosa:**
   * Una runa mono-objetivo o de contacto directo ($1\text{m}$) sin efectos secundarios complejos puede concentrar una mayor carga de dados de daño sin verse penalizada con áreas reducidas ni requisitos extra.
5. **Compensación por Vulnerabilidad Rúnica:**
   * A diferencia de los conjuros lanzados al aire, toda runa exige **soporte físico**, **doble tirada** (*Grabado* e *Imbución*), requiere contacto físico para trazarse y **genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)** si se ejecuta dentro del rango cuerpo a cuerpo de un enemigo.
6. **Regla de Oro de la Duración vs. Enfriamiento:**
   * El *Tiempo de Enfriamiento (Cooldown)* de cualquier grado de una runa debe ser **siempre estrictamente superior** a los *Turnos de Duración* de su efecto activo (mínimo $+1\text{ turno}$ por encima de la duración), evitando bucles permanentes de inmunidad, vuelo o control.
7. **Restricción Estricta en Runas Tipo 1 (Trucos Gratuitos):**
   * Las runas de **Tipo 1 ($\text{IPB } 0\text{–}1$, $\text{CD } 8$, $0\text{ recurso}$)** nunca pueden superar $1\text{d}6$ (o $2\text{d}4$ sin efectos), no bloquean la regeneración pasiva de Maná al final del turno y **no pueden aplicar estados alterados severos ni efectos prolongados** (máximo $1\text{ turno}$ de efecto menor).

---

## 2. Sistema de Calibración Matemática: Índice de Poder Bruto ($\text{IPB}$)

Para validar cada uno de los **4 niveles (Tipo 1, Tipo 2, Tipo 3 y Tipo 4)** de una nueva runa, calcula su **Índice de Poder Bruto** mediante la fórmula universal:

$$\text{IPB} = M + AC + N$$

### A. Factor de Magnitud ($M$) — Sistema Multidado, Escudo y Sanación
Calcula el **Promedio Matemático** de todos los dados de daño, mitigación o curación del nivel evaluado:

| Puntos ($M$) | Nivel de Magnitud | Rango de Promedio | Ejemplos de Combinaciones de Dados | Equivalencia Defensiva / Curativa |
| :--- | :--- | :--- | :--- | :--- |
| **0** | Nula | $0$ | Sin dados de daño ni sanación (utilidad pura, información, movilidad). | Sin mitigación directa. |
| **1** | Menor | $2.5 - 4.5$ | $1\text{d}4$, $1\text{d}6$, $2\text{d}4$ *(bajo)* | Escudo o cura leve ($1\text{d}4$ / $1\text{d}6$). |
| **2** | Moderada | $5.0 - 8.5$ | $2\text{d}4$, $1\text{d}8$, $1\text{d}10$, $2\text{d}6$, $3\text{d}4$ | Escudo o cura táctica ($2\text{d}4$ / $2\text{d}6$). |
| **3** | Alta | $9.0 - 13.5$ | $2\text{d}8$, $3\text{d}6$, $4\text{d}4$, $2\text{d}10$, $3\text{d}8$ *(bajo)* | Escudo robusto o cura sólida ($2\text{d}8$ / $3\text{d}6$). |
| **4** | Crítica | $14.0 - 20.0$ | $3\text{d}8$, $4\text{d}6$, $3\text{d}10$, $5\text{d}6$, $4\text{d}8$ | Escudo mayor o sanación de emergencia ($4\text{d}6$ / $3\text{d}8$). |
| **5** | Catastrófica | $20.5 - 28.0$ | $4\text{d}10$, $5\text{d}8$, $6\text{d}6$, $6\text{d}8$ | Inmunidad temporal o barrera grupal absoluta. |

* **Regla de Concentración de Dados (*Burst* vs. *DoT / HoT*):**
  * Si la runa descarga todo su daño o sanación de forma **instantánea** al activarse, usa el valor de $M$ de la tabla.
  * Si el efecto se reparte a lo largo de varios turnos (daño periódico o aura de regeneración continua), suma los dados totales de toda su duración y **resta $1$ punto a $M$** (mínimo $1$), ya que los objetivos tienen margen para salir del área o disipar la runa.
* **Bonificador de Talento Mágico:** El modificador plano del talento (ej. $+\text{Arcano}$, $+\text{Elemental}$, $+\text{Fe}$) se suma **una sola vez** al resultado total de la tirada, nunca por cada dado individual.

### B. Factor de Área y Control ($AC$)
Suma los puntos correspondientes al alcance espacial y capacidad de control del grado evaluado:
* **$+0$ (Contacto / Objetivo Único):** Afecta exclusivamente a 1 criatura que pise/toque la runa ($1\text{m}$) o al portador del glifo.
* **$+1$ (Proximidad / Control Menor):** Radio de explosión/aura de $2\text{m}$, desplazamiento forzado breve ($2\text{m}$), ralentización o estado alterado menor de $1\text{ turno}$.
* **$+2$ (Área Local / Control Táctico):** Radio de $3\text{m} - 4\text{m}$, o aplicación de estados tácticos oficiales durante $2\text{–}3\text{ turnos}$ (ej. *Incendiado*, *Inmovilizado*, *Silenciado*, *Ralentizado*).
* **$+3$ (Área Amplia / Control Severo):** Radio de $5\text{m}$ o superior, o estados incapacitantes severos (*Aturdido*, *Alteración Mental*) en área.

### C. Factor de Naturaleza y Preparación ($N$)
Ajusta el índice según la versatilidad operativa y el modo de ejecución del glifo:
* **$-2$ (Ritual Rúnico / Fuera de Combate):** Trazados complejos diseñados para exploración, sellado de puertas o logística (requieren más de 10 minutos de tallado; no utilizables en combate activo).
* **$+0$ (Estándar / Trampa Directa):** Trampa de suelo, glifo de contacto o detonación limpia que se resuelve en un único disparador.
* **$+1$ (Versatilidad / Aura Sostenida / Multiefecto):** Puede grabarse sobre cualquier objeto o criatura con activación inmediata, irradia un aura continua de $2\text{m}$ durante varios turnos, o combina daño directo con estados persistentes y terreno adverso.

---

## 3. Matriz Maestra de Calibración Rúnica (v1.2)

Una vez calculado el **$\text{IPB}$** de cada grado de la runa, el diseño debe ajustarse estrictamente a los parámetros de su fila correspondiente:

| Tipo de Runa | Rango $\text{IPB}$ | Equivalencia Mágica | CD Base (Grabado e Imbución) | Acciones Requeridas | Coste (Maná / Espíritu) | Coste Cordura (Sombras) | Ranuras Requeridas | Enfriamiento (Cooldown) | Ataque de Oportunidad |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Tipo 1** | **$0 - 1$** | **Truco** | **CD 8** | **1 Acción** | **0** *(Gratuita)* | **0** | 1 Ranura | $1\text{ turno}$ | **Sí (Todas)** |
| **Tipo 2** | **$2 - 3$** | **Hechizo Rápido** | **CD 10** | **1 Acción** | **3** | **3** | 1 – 2 Ranuras | $3\text{ turnos}$ | **Sí (Todas)** |
| **Tipo 3** | **$4 - 5$** | **Hechizo Básico** | **CD 12** | **2 Acciones** | **5** | **6** | 2 – 3 Ranuras | $4 - 5\text{ turnos}$ | **Sí (Todas)** |
| **Tipo 4** | **$6 - 7$** | **Hechizo Potente** | **CD 15** | **3 Acciones** *(Prolongado)* | **8** | **11** | 3 – 4 Ranuras | $6 - 7\text{ turnos}$ | **Sí (Todas)** |

### Reglas Vinculantes de Ejecución y Compensación
1. **Límite de Acciones según Carga de Dados:**
   * Ninguna runa de **1 Acción** (Tipos 1 y 2) puede tener un Factor de Magnitud superior a **$M = 2$** (o $M = 3$ únicamente si es mono-objetivo sin área ni estados).
   * Cualquier grado de runa que alcance **$M = 4$** (ej. $4\text{d}6$, $3\text{d}8$, $4\text{d}8$) requiere obligatoriamente **3 Acciones (*Lanzamiento Prolongado*)**, representando el tiempo de canalización y cierre geométrico necesario para contener tal energía.
2. **Compensación por Eficiencia:**
   * Si se diseña una runa con una ventaja operativa excepcional respecto a su fila (por ejemplo, reducir el tiempo de trazado de Tipo 3 de $2\text{ acciones}$ a $1\text{ acción}$, o ampliar su radio de activación por encima del estándar), debe compensarse incrementando en **$+1$ su coste de Ranuras** o **$+1\text{ turno}$ su Enfriamiento**.
3. **Runas Rituales / Cataclísmicas ($\text{IPB } 8+$):**
   * Los grandes círculos de ritual o sellos de asedio con $\text{IPB } 8$ o superior ($M = 5$, como $5\text{d}8$ o $6\text{d}6$ en área) quedan fuera del escalado portátil de 4 grados y se catalogan como **Sellos Rituales Mayores** (requieren preparación fuera de combate, $10\text{–}12$ de Maná/Espíritu o $15\text{–}20$ de Cordura, y $4\text{–}5$ ranuras).
4. **Doble Fase y Fijación de Salvación:**
   * Toda runa requiere superar la **Fase 1 (Grabado: $1\text{d}20 + \text{SAB} + \text{Inscripción}$)** y la **Fase 2 (Imbución: $1\text{d}20 + \text{Atributo} + \text{Talento}$)** contra la **CD Base** del Tipo elegido. El resultado total obtenido en la tirada de **Imbución** fija la **CD Defensiva** que deberán superar los enemigos para resistir o disipar la runa.

---

## 4. Anatomía Estándar de una Ficha de Runa

Toda nueva runa debe documentarse mediante los siguientes **8 bloques obligatorios** para evitar ambigüedades en mesa:

1. **Identificador y Nombre:** Nombre evocador y claro que identifique la función del glifo (ej. *Runa de Caída de Pluma*, *Runa de Fuego*).
2. **Escuela / Rama Mágica y Recurso:** Talento mágico que canaliza la Fase 2 de Imbución (*Arcano, Vil, Naturaleza, Nigromancia* con **Maná**; *Fe, Elemental, Chi* con **Espíritu**; o *Sombras* con **Cordura**).
3. **Tipo de Activación:**
   * *Activación Inmediata / Portátil:* Detona al completarse la imbución o al cumplirse una condición automática sobre el portador/objeto.
   * *Trampa de Proximidad / Contacto:* Detona cuando una criatura entra en su radio ($1\text{m}$ contacto o $2\text{m}+$ proximidad).
   * *Aura Sostenida:* Irradia un efecto continuo dentro de un radio de $2\text{m}$ mientras el usuario permanezca sobre ella.
4. **Descripción Base:** Resumen conceptual en 1–2 frases de la fantasía y función del glifo.
5. **Preparación y Soporte:** Superficies válidas donde puede grabarse (*suelo, muros, puertas, armas, escudos, tablillas, vitelas o piel/ropajes de una persona*).
6. **Salvación / Contramedida:** Tirada defensiva exacta que realiza el objetivo contra la **CD de Imbución** del creador (*Defensa Ágil*, $\text{FUE} + \text{Brutalidad}$, $\text{VOL} + \text{Resistencia Mágica}$, etc.) y el efecto parcial si la supera (ej. mitad de daño y sin estado alterado).
7. **Trazado Progresivo (Tipos 1 a 4):** Evolución visual y geométrica acumulativa del dibujo desde líneas guía simples (Tipo 1) hasta bordes duplicados con sub-runas de relleno (Tipo 4).
8. **Escalado Mecánico (Tipos 1 a 4) con Auditoría $\text{IPB}$:** Efecto exacto, combinación de dados, área, duración, enfriamiento y desglose del cálculo $\text{IPB}$ para cada uno de los 4 grados.

---

## 5. Flujo de Trabajo Paso a Paso para Crear una Nueva Runa

1. **Paso 1 — Concepto, Soporte y Activación:**
   * Define el nombre, la rama mágica, el rol táctico (*Ofensiva, Defensiva, Control, Sanación o Utilidad/Movilidad*), las superficies físicas válidas y su disparador.
2. **Paso 2 — Diseño de la Evolución Geométrica (Trazados 1 a 4):**
   * Parte de un símbolo central sencillo para **Tipo 1** (ejecutable en 1 acción) y añade vectores secundarios, cierres geométricos y patrones rúnicos hasta **Tipo 4** (justificando visualmente sus 3 acciones de *Lanzamiento Prolongado*).
3. **Paso 3 — Definición de Dados y Efectos por Grado (Tipos 1 a 4):**
   * Elige la combinación de dados acorde a cada nivel (ej. escalar de $1\text{d}4 \rightarrow 2\text{d}4 \rightarrow 3\text{d}6 \rightarrow 4\text{d}6$, o reducir dados para ganar área y estados alterados oficiales) y decide si el efecto es instantáneo (*Burst*) o sostenido (*DoT/HoT*).
4. **Paso 4 — Cálculo y Auditoría del $\text{IPB}$:**
   * Aplica $\text{IPB} = M + AC + N$ en cada uno de los 4 niveles y verifica que encajen estrictamente en su rango obligatorio:
     * **Tipo 1:** $\text{IPB } 0 - 1$
     * **Tipo 2:** $\text{IPB } 2 - 3$
     * **Tipo 3:** $\text{IPB } 4 - 5$
     * **Tipo 4:** $\text{IPB } 6 - 7$
5. **Paso 5 — Checklist de Seguridad Final:**
   * *¿El Tipo 1 cuesta $0$ de recurso y tiene $\text{IPB} \le 1$?*
   * *¿Si un nivel alcanza $M = 4$, está ubicado en Tipo 4 ($3\text{ acciones}$)?*
   * *¿El enfriamiento es estrictamente mayor que la duración en turnos del efecto?*
   * *¿Están especificadas las tiradas de salvación enemigas y los efectos deterministas sin margen de ambigüedad?*

---

## 6. Ejemplos Oficiales Calibrados con Auditoría $\text{IPB}$

### Ejemplo A: Runa de Caída de Pluma *(Utilidad / Movilidad)*
* **Rama Mágica y Recurso:** Arcano o Naturaleza (Maná) / Elemental (Espíritu).
* **Activación:** Activación Inmediata (al completarse la imbución o al iniciar una caída).
* **Descripción Base:** Glifo ligero que altera la gravedad alrededor del portador, reduciendo drásticamente su velocidad de descenso para evitar todo daño por caída.
* **Preparación:** Puede grabarse sobre una superficie, objetos o directamente sobre la vestimenta/piel de una persona.
* **Salvación:** No aplica (efecto beneficioso sobre objetivo voluntario).
* **Evolución de Trazado y Escalado Mecánico:**
  * **Tipo 1 (Truco — CD 8 | 1 Acción | 0 Recurso | Cooldown 1 turno | $\text{IPB} = 1$):**
    * *Cálculo IPB:* $M=0$ (sin daño) + $AC=0$ (solo portador) + $N=1$ (activación portátil inmediata) = **$\text{IPB } 1$**.
    * *Trazado:* Líneas simples y rectas que forman un patrón estelar con forma de pluma de ave.
    * *Efecto:* Reduce la velocidad de caída del portador durante **$1\text{ turno}$** (hasta $15\text{m}$ de descenso), evitando por completo el daño por impacto al aterrizar.
  * **Tipo 2 (Rápido — CD 10 | 1 Acción | 3 Recurso | Cooldown 3 turnos | $\text{IPB} = 2$):**
    * *Cálculo IPB:* $M=0$ + $AC=1$ (control de caída y postura) + $N=1$ (portátil) = **$\text{IPB } 2$**.
    * *Trazado:* Se añaden más líneas transformando el patrón estelar de una pluma en una forma más parecida a un ave en vuelo.
    * *Efecto:* Reduce la velocidad de caída durante **$2\text{ turnos}$** (hasta $30\text{m}$), evitando todo daño por caída y permitiendo aterrizar de pie sin quedar derribado.
  * **Tipo 3 (Básico — CD 12 | 2 Acciones | 5 Recurso | Cooldown 5 turnos | $\text{IPB} = 4$):**
    * *Cálculo IPB:* $M=1$ (equivalente a mitigación/movilidad táctica) + $AC=2$ (planeo direccional sostenido) + $N=1$ = **$\text{IPB } 4$**.
    * *Trazado:* Se añaden líneas rectas que unen las puntas de las alas creando una figura cerrada con forma de ave.
    * *Efecto:* Reduce la velocidad de caída durante **$3\text{ turnos}$** (hasta $60\text{m}$) evitando todo daño por impacto, y permite planear rectificando la dirección de caída hasta **$10\text{m}$ horizontales por turno**.
  * **Tipo 4 (Potente — CD 15 | 3 Acciones Prolongadas | 8 Recurso | Cooldown 7 turnos | $\text{IPB} = 6$):**
    * *Cálculo IPB:* $M=2$ (transformación mayor) + $AC=3$ (vuelo libre tridimensional) + $N=1$ = **$\text{IPB } 6$**.
    * *Trazado:* Se duplican las líneas conformando un borde más grueso y relleno compuesto por patrones y sub-runas de levitación.
    * *Efecto:* Al activarse, brotan de la espalda del portador **alas de fénix arcanas** hechas de magia pura durante **$3\text{ turnos}$**, otorgando **Vuelo controlado** con velocidad de movimiento base ($20\text{m}$ por acción de movimiento) e inmunidad total al daño por caída mientras duren.

### Ejemplo B: Runa de Fuego *(Ofensiva / Trampa de Terreno)*
* **Rama Mágica y Recurso:** Arcano o Vil (Maná) / Elemental (Espíritu).
* **Activación:** Activación Inmediata por Proximidad ($1\text{m}$ de contacto en Tipo 1–2; $2\text{m}$–$3\text{m}$ de radio en Tipo 3–4).
* **Descripción Base:** Trampa ígnea grabada sobre el terreno que detona en una llamarada al ser pisada o activada.
* **Preparación:** Puede grabarse en cualquier superficie sólida, aunque suele trazarse en el suelo para emboscadas.
* **Salvación:** *Defensa Ágil* ($1\text{d}20 + \text{DES} + \text{Acrobacias}$) contra la **CD de Imbución** del creador (superarla reduce el daño a la mitad y evita el empujón y el estado *Incendiado*).
* **Evolución de Trazado y Escalado Mecánico:**
  * **Tipo 1 (Truco — CD 8 | 1 Acción | 0 Recurso | Cooldown 1 turno | $\text{IPB} = 1$):**
    * *Cálculo IPB:* $M=1$ ($1\text{d}4$, promedio $2.5$) + $AC=0$ ($1\text{m}$, 1 objetivo) + $N=0$ = **$\text{IPB } 1$**.
    * *Trazado:* Tres anillas concéntricas que nacen del mismo punto de inicio, una dentro de otra.
    * *Efecto:* Causa un pequeño fogonazo que inflige **$1\text{d}4 + \text{Talento Mágico}$** de daño de Fuego al enemigo que pise la runa ($1\text{m}$).
  * **Tipo 2 (Rápido — CD 10 | 1 Acción | 3 Recurso | Cooldown 3 turnos | $\text{IPB} = 2$):**
    * *Cálculo IPB:* $M=2$ ($2\text{d}4$, promedio $5.0$) + $AC=0$ ($1\text{m}$) + $N=0$ = **$\text{IPB } 2$**.
    * *Trazado:* Se añade un trazo en forma de «Y» desde la unión de las tres anillas.
    * *Efecto:* Provoca un fogonazo más potente que inflige **$2\text{d}4 + \text{Talento Mágico}$** de daño de Fuego a los objetivos situados sobre la runa ($1\text{m}$).
  * **Tipo 3 (Básico — CD 12 | 2 Acciones | 5 Recurso | Cooldown 5 turnos | $\text{IPB} = 5$):**
    * *Cálculo IPB:* $M=2$ ($2\text{d}6$, promedio $7.0$) + $AC=2$ (radio de $2\text{m}$ + estado *Incendiado* 2 turnos + empujón $2\text{m}$) + $N=1$ (multiefecto persistente) = **$\text{IPB } 5$**.
    * *Trazado:* Los espacios entre anillas se rellenan con runas de fuego, se engruesan los trazos y se añaden dos líneas interiores más una anilla extra entre la mediana y la grande.
    * *Efecto:* Causa una fuerte explosión de llamas en un radio de **$2\text{m}$** que inflige **$2\text{d}6 + \text{Talento Mágico}$** de daño de Fuego, aplica el estado ***Incendiado*** durante **$2\text{ turnos}$** y repele **$2\text{m}$** hacia atrás a quienes fallen la salvación.
  * **Tipo 4 (Potente — CD 15 | 3 Acciones Prolongadas | 8 Recurso | Cooldown 7 turnos | $\text{IPB} = 7$):**
    * *Cálculo IPB:* $M=3$ ($3\text{d}6$, promedio $10.5$) + $AC=3$ (radio de $3\text{m}$ + *Incendiado* 3 turnos + empujón $3\text{m}$) + $N=1$ (multiefecto persistente) = **$\text{IPB } 7$**.
    * *Trazado:* Se completa la anilla exterior dibujando los patrones ígneos finales en todo el perímetro.
    * *Efecto:* Erige una columna devastadora de llamas en un radio de **$3\text{m}$** que inflige **$3\text{d}6 + \text{Talento Mágico}$** de daño de Fuego a todos los enemigos en la zona y circundantes, repele **$3\text{m}$** y aplica el estado ***Incendiado*** durante **$3\text{ turnos}$**.

---

## 7. Plantilla en Blanco para Nuevas Runas (v1.2)

Copia y rellena esta plantilla cada vez que diseñes una nueva runa:

```markdown
### [Nombre de la Runa] *(Rol Táctico)*
* **Rama Mágica y Recurso:** [Ej. Arcano (Maná) / Fe (Espíritu) / Sombras (Cordura)]
* **Activación:** [Activación Inmediata / Trampa de Proximidad / Aura Sostenida]
* **Descripción Base:** [Resumen breve de su efecto y fantasía]
* **Preparación:** [Superficies válidas donde puede grabarse]
* **Salvación:** [Tirada defensiva enemiga contra la CD de Imbución, o "No aplica"]
* **Evolución de Trazado y Escalado Mecánico:**
  * **Tipo 1 (Truco — CD 8 | 1 Acción | 0 Recurso | Cooldown 1 turno | IPB 0–1):**
    * *Cálculo IPB:* $M=\_ + AC=\_ + N=\_ = \mathbf{\_}$
    * *Trazado:* [Descripción visual inicial]
    * *Efecto:* [Efecto determinista calibrado a nivel Truco]
  * **Tipo 2 (Rápido — CD 10 | 1 Acción | 3 Recurso | Cooldown 3 turnos | IPB 2–3):**
    * *Cálculo IPB:* $M=\_ + AC=\_ + N=\_ = \mathbf{\_}$
    * *Trazado:* [Evolución geométrica intermedia]
    * *Efecto:* [Efecto determinista calibrado a nivel Rápido]
  * **Tipo 3 (Básico — CD 12 | 2 Acciones | 5 Recurso | Cooldown 5 turnos | IPB 4–5):**
    * *Cálculo IPB:* $M=\_ + AC=\_ + N=\_ = \mathbf{\_}$
    * *Trazado:* [Engrosamiento y sub-runas]
    * *Efecto:* [Efecto determinista calibrado a nivel Básico]
  * **Tipo 4 (Potente — CD 15 | 3 Acciones Prolongadas | 8 Recurso | Cooldown 7 turnos | IPB 6–7):**
    * *Cálculo IPB:* $M=\_ + AC=\_ + N=\_ = \mathbf{\_}$
    * *Trazado:* [Forma maestra completa]
    * *Efecto:* [Efecto determinista calibrado a nivel Potente]
```