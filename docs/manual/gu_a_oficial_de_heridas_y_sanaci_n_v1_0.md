# 🩸 Guía Oficial de Heridas y Sanación (Versión 1.0)
**Manual de Trauma Físico, Localización Anatómica, Estabilización y Balance de Mesa**

Esta guía consolida, estandariza y equilibra las reglas de **Heridas y Sanación** dentro del ecosistema del **Gran Libro de las Cosas**. Actúa como el vínculo mecánico entre el daño recibido en combate, la mitigación de armaduras, los **Estados Alterados** (*Guía Oficial de Estados Alterados v1.0*) y la toma de decisiones tácticas de los sanadores y médicos de campaña.

---

## 1. Filosofía del Sistema: Aguante (HP) vs. Trauma Físico (Heridas)

En este sistema, las heridas no se calculan mediante porcentajes abstractos de vida restante. Se establece una distinción fundamental entre dos capas de supervivencia:

* **Puntos de Vida (HP / Aguante):** Representan la fatiga física, los esquives de último segundo, las magulladuras menores y la capacidad general de seguir luchando.
* **Heridas (Daño Estructural):** Representan el trauma físico real (laceraciones profundas, fracturas, quemaduras severas, hemorragias o perforaciones) causado por impactos masivos, golpes críticos o fallos defensivos graves.

### El Dilema Táctico del Sanador
Un sanador en combate (ya sea mediante magia de Luz, Naturaleza, Agua, Chi o Medicina mundana) debe tomar decisiones críticas en su economía de acciones:
1. **Restaurar HP rápidamente** para evitar que un aliado caiga a $0\text{ PV}$ (*Pre-Muerte*), pero dejando activos los penalizadores y estados alterados de sus heridas.
2. **Invertir acciones y recursos en tratar Heridas** para eliminar estados incapacitantes (*Sangrado, Cojera, Aturdido, Quemado*) antes de que se acumulen y se agraven.

> **Regla Vinculante de Curación:** Los hechizos, pociones y habilidades que restauran únicamente Puntos de Vida (HP) **no eliminan las Heridas** ni los Estados Alterados derivados de ellas (salvo que la descripción del conjuro indique explícitamente que purga o cierra heridas).

---

## 2. Cálculo de Daño Masivo y Regla de Mitigación

Para determinar si un ataque individual provoca una herida por umbral de daño, **siempre se toma el daño neto final** que atraviesa las defensas del objetivo:

$$\text{Daño Neto} = \text{Daño Entrante} - \text{Mitigación (Armadura / Escudo / Fortaleza / Red. Mágica)}$$

* Si la armadura o un escudo absorben el golpe y el daño neto recibido por el personaje es menor al umbral requerido, **no se produce herida**.
* El atributo **Constitución ($\text{CON}$)** utilizado para calcular los umbrales corresponde a la puntuación base del personaje (mínimo $1$).

---

## 3. Clasificación de Heridas, Origen y Consecuencias

Existen **tres grados de gravedad** para las heridas. Un personaje puede sufrir múltiples heridas simultáneas en distintas partes del cuerpo, pero las heridas del mismo grado se acumulan y agravan si no se tratan a tiempo.

### A. Herida Leve (Trauma Superficial)
Representa cortes superficiales, contusiones dolorosas, quemaduras de primer grado o esguinces menores.

* **Origen según Categoría del Objetivo:**
  * **Personajes (Novato / Normal) y PNJs estándar:** Se produce al recibir en un **único impacto** un daño neto superior a su puntuación de **Constitución**, con un **mínimo absoluto de $5\text{ puntos}$ de daño** tras aplicar armadura y resistencias (ej. si tienes $\text{CON } 3$, necesitas recibir al menos $5$ de daño; si tienes $\text{CON } 7$, necesitas recibir $8$ o más).
  * **Enemigos Élite y Jefes:** Debido a su envergadura y resistencia sobrehumana, el daño neto de un solo impacto debe superar **el doble de su Constitución ($2 \times \text{CON}$)**, con un mínimo de **$10\text{ puntos}$** para *Élites* y **$15\text{ puntos}$** para *Jefes* (ajustable por el Máster según el tamaño de la criatura).
* **Consecuencias Mecánicas:**
  * Por sí sola, una Herida Leve no impone penalizadores numéricos inmediatos (representa el aviso táctico antes de un trauma mayor), pero **genera dolor localizado** en la zona impactada.
  * **Regla de Agravamiento:** Si un personaje acumula **3 Heridas Leves** sin tratar, estas se agravan por estrés estructural y **se transforman automáticamente en 1 Herida Moderada** (limpiando el contador de leves).
* **Tratamiento:** Requiere **1 Acción** del sanador y superar una tirada de dificultad base **DT 8** (**DT 10** si el personaje se cura a sí mismo).

---

### B. Herida Moderada (Trauma Estructural)
Representa huesos fisurados o fracturados, tendones desgarrados, conmociones craneales o quemaduras profundas.

* **Origen:**
  * Al sufrir un **Golpe Crítico Natural ($20$)** en combate (salvo que la defensa también obtenga un $20$ natural).
  * Al caer víctima de trampas letales, caídas de gran altura o impactos ambientales severos.
  * Al acumular **3 Heridas Leves**.
* **Consecuencias Mecánicas:**
  * Aplica de forma inmediata un **Estado Alterado duradero** (ver *Tabla de Localización* en la Sección 4) acorde con el tipo y zona del impacto (ej. *Derribado / Cojera*, *Aturdido*, *Quemado* o penalizadores a tiradas físicas).
  * **Regla de Agravamiento:** Si un personaje acumula **2 Heridas Moderadas** sin tratar, el trauma combinado colapsa su organismo y **se transforma automáticamente en 1 Herida Grave** (activando sus efectos letales de inmediato).
* **Tratamiento:** El sanador debe invertir **1 Acción** y superar una tirada de dificultad base **DT 10** (**DT 12** si es a uno mismo) enfocada específicamente en tratar la herida. Al tener éxito, la herida se cierra y **elimina el Estado Alterado asociado**.

---

### C. Herida Grave (Trauma Letal)
Representa perforaciones de órganos internos, hemorragias arteriales profusas, aplastamientos severos o mutilación/cercenamiento de extremidades.

* **Origen:**
  * Al sufrir un **Supercrítico** (Crítico Natural $20$ del atacante frente a Pifia Natural $1$ del defensor).
  * Al acumular **2 Heridas Moderadas**.
  * De forma instantánea al **caer a $0\text{ PV}$ (estado de Pre-Muerte)** por daño letal (no aplica si se cae inconsciente por golpes no letales a *Puntos Vitales*).
* **Consecuencias Mecánicas:**
  * Aplica inmediatamente el estado **Sangrado** ($1\text{d}4$ de daño directo al inicio de cada turno, $+1$ si realiza movimientos bruscos) junto con una **incapacitación severa** según la zona afectada (pérdida de uso de una extremidad, reducción del movimiento base a la mitad o penalizador de $-3$ a tiradas físicas).
  * **Riesgo de Mutilación:** En un *Supercrítico* de arma cortante o aplastante masiva, el Máster puede dictaminar la pérdida o inutilización permanente de una extremidad (susceptible de prótesis de Ingeniería, injertos de Nigromancia en No-muertos o regeneración mágica mayor).
* **Tratamiento (Estabilización vs. Curación Total):**
  * **En combate (Estabilización):** Requiere **1 Acción** (o **2 Acciones** si el paciente está en *Pre-Muerte* y sangrando simultáneamente) y superar una tirada de dificultad base **DT 12** (**DT 14** a uno mismo). Un éxito **estabiliza al paciente**, deteniendo el *Sangrado* y el riesgo de muerte inmediata, pero mantiene un penalizador residual de **$-1$ a acciones físicas** hasta completar un **Descanso Largo** asistido.
  * **Riesgo de Mala Praxis (Pifia Natural $1$):** Si el sanador obtiene un **$1$ natural** al intentar tratar una Herida Grave en pleno combate, la intervención sale mal (hemorragia abierta o choque traumático) y el paciente sufre **$1\text{d}6$ de daño directo** (ignorando armadura).

---

## 4. Tabla de Localización Anatómica y Efectos por Zona

Para conectar las Heridas con el sistema de **Armaduras Localizadas** (*Cabeza, Pecho, Guantes/Manos y Piernas*) y los **Estados Alterados** (*Guía Oficial de Estados Alterados v1.0*), se utiliza la siguiente matriz de referencia rápida cuando se produce una **Herida Moderada** o **Herida Grave**:

| Zona Impactada (Ranura) | Efecto de Herida Moderada | Efecto de Herida Grave (Además de *Sangrado*) |
| :--- | :--- | :--- |
| **Cabeza** *(Cráneo / Cuello)* | **Aturdido** ($1\text{ turno}$, se rompe al recibir daño directo) o **$-2$ a Percepción e Inteligencia** por conmoción hasta ser tratada. | **Aturdido** ($1\text{ turno}$) + **Desventaja** en todas las tiradas de percepción y concentración mágica hasta estabilizarse. |
| **Pecho** *(Torso / Costillas)* | **$-2$ a tiradas de Fuerza y Constitución** (dolor agudo al respirar y girar el torso) hasta ser tratada. | **Fatiga (+2 acumulaciones inmediatas)** por colapso respiratorio + **$-3$** a tiradas físicas hasta estabilizarse. |
| **Guantes / Manos** *(Brazos / Hombros)* | **Desarmado** (suelta el objeto/arma de esa mano) y **$-2$ a tiradas de ataque o Juego de Manos** con ese brazo. | **Extremidad inutilizada:** No puede empuñar armas, escudos ni realizar gestos somáticos con ese brazo hasta estabilizarse. |
| **Piernas** *(Muslos / Pies)* | **Derribado** al instante y **Ralentizado** (movimiento reducido a la mitad y sin movimiento gratuito) hasta ser tratada. | **Cojera severa:** Movimiento reducido a **$1\text{ metro}$** (arrastrándose) y **$-3$ a Defensa Ágil y Acrobacias** hasta estabilizarse. |
| **Daño Elemental / Térmico** *(Cualquier zona)* | Si el origen es Fuego/Ácido masivo, aplica el estado **Quemado** ($-2$ FUE/DES, $-1$ mitigación de armadura en la zona). | Aplica **Quemado** + **$-2$ a Resiliencia y Fortaleza** por shock térmico/tóxico hasta recibir tratamiento especializado. |

*(Nota: Si el impacto no tuvo una zona declarada previamente, el Máster determinará la zona según la narrativa del golpe, tomando el **Pecho** como zona por defecto).*

---

## 5. Métodos de Sanación, Tiradas y Dificultades

Tratar una herida no depende únicamente de la fuerza bruta, sino de la precisión anatómica, el criterio clínico o la canalización curativa. El sanador elige la vía que mejor se adapte a su personaje:

* **Vía Médica / Profesión (Mundana):**
  $$\text{Tirada} = 1\text{D}20 + \text{Sabiduría} + \text{Nivel de Profesión (Medicina)}$$
  *(Alternativa de campo sin profesión médica en entornos salvajes: $1\text{D}20 + \text{Sabiduría} + \text{Supervivencia}$ con un penalizador de $-2$).*
* **Vía Mágica / Espiritual (Sagrada, Naturaleza, Agua, Chi):**
  $$\text{Tirada} = 1\text{D}20 + \text{Atributo Mágico (INT o VOL)} + \text{Talento de Escuela}$$
  *(Nota: Usar magia para cerrar una herida **no consume ranuras adicionales**, pero exige gastar al menos el coste de recurso de un hechizo **Rápido ($2\text{ Maná / Espíritu}$)** para Herida Leve/Moderada, o **Básico ($4\text{ Maná / Espíritu}$)** para estabilizar una Herida Grave).*

### Tabla Maestra de Dificultades de Sanación

| Gravedad de la Herida | DT (A un Aliado) | DT (A Uno Mismo) | Acción Requerida | Efecto del Éxito |
| :--- | :---: | :---: | :---: | :--- |
| **Herida Leve** | **8** | **10** | $1\text{ Acción}$ | Cierra la herida. Si se consumen vendas/suministros médicos, restaura además **$1\text{d}4\text{ PV}$**. |
| **Herida Moderada** | **10** | **12** | $1\text{ Acción}$ | Cierra la herida y **elimina el Estado Alterado** provocado por el trauma. |
| **Herida Grave** | **12** | **14** | $1\text{ Acción}$ *(o $2$ si está en Pre-Muerte)* | **Estabiliza al paciente:** Detiene el *Sangrado* y el riesgo letal inmediato. |

---

## 6. Reglas de Balance v1.0 y Suministros Médicos

Para mantener el equilibrio entre clases sanadoras, consumibles de profesión (*Medicina / Alquimia / Sastrería*) y el ritmo de los combates:

1. **Bonificador por Suministros Médicos (Kit de Primeros Auxilios / Vendas):**
   * Utilizar vendas esterilizadas, tablillas o ungüentos fabricados mediante profesiones otorga un bonificador de **$+2$ a la tirada de Medicina** y añade **$1\text{d}4\text{ PV}$** adicionales al tratar Heridas Leves o Moderadas (máximo una vez por herida tratada).
2. **Inmunidad de Criaturas No-Vivas y Constructos:**
   * Los personajes y criaturas **No-muertos** (Renegados, esqueletos, necrófagos) y los **Constructos / Elementales** no sufren *Sangrado* biológico estándar ni se benefician de *Medicina* convencional; sus "heridas" representan daños estructurales (huesos astillados, armazón roto) que se reparan mediante **Nigromancia, Sombras, Sastrería/Herrería de campaña o magia Elemental** usando las mismas DTs de la tabla.
3. **Límite de Reintentos en el Mismo Turno:**
   * Si un sanador falla una tirada para tratar una Herida Moderada o Grave, **no puede volver a intentarlo sobre la misma herida en ese mismo turno** (ni siquiera usando acciones extra como *Aventajado/a*); deberá esperar a su siguiente turno o dejar que otro aliado lo intente.
4. **Recuperación durante Descansos:**
   * **Descanso Corto ($30 - 60\text{ min}$):** Permite tratar todas las **Heridas Leves** del grupo con **Ventaja** en las tiradas de Medicina (consumiendo 1 carga de suministros médicos). Las Heridas Moderadas y Graves no sanan solas en un descanso corto.
   * **Descanso Largo ($6 - 8\text{ horas}$ en refugio seguro):** Sana automáticamente todas las **Heridas Leves** y elimina los penalizadores residuales de las **Heridas Graves ya estabilizadas**. Las Heridas Moderadas o Graves **no tratadas** impiden recuperar el máximo de PV hasta que sean atendidas con éxito.