# ⚡ Guía Oficial de Estados Alterados (Versión 1.0)

**Manual de Condiciones Tácticas, Control de Masas, Desgaste y Balance de Mesa**

Esta guía consolida, estandariza y equilibra los **Estados Alterados** dentro del ecosistema del **Gran Libro de las Cosas**. Este documento establece una estructura única de **cinco secciones obligatorias** para cada estado, unifica mecánicas redundantes e introduce reglas de balance inspiradas en el combate táctico por turnos de *World of Warcraft* para evitar bloqueos injustos, bucles infinitos o muertes instantáneas.

---

## 1. Filosofía y Leyes Generales de los Estados Alterados

1. **Regla de No Duplicidad (Unificación Conceptual):** Las distintas manifestaciones narrativas de un mismo bloqueo mecánico comparten un único estado oficial:
   * **Alteración Mental** unifica *Miedo, Pánico, Locura, Paranoia* y *Embelesado*.
   * **Inmovilizado / Agarrado** unifica *Enraizado* y *Agarrado*.
   * **Fatiga** unifica el agotamiento por viaje/entorno y el desgaste extremo de combate.
   * **Pre-Muerte** representa el único estado tratable al llegar a $0\text{ PV}$ (siendo *Muerto* un desenlace permanente y no un estado de combate).
2. **Aplicación en el Orden de Turnos:**
   * Los estados de **pérdida de control o incapacidad** (*Aturdido, Alteración Mental, Silenciado, Derribado*) surten efecto de forma inmediata. Si el personaje ya había resuelto su turno en la ronda actual, las penalizaciones defensivas aplican al instante y la pérdida de acciones se ejecuta en su siguiente turno.
   * Los estados de **daño periódico (*DoTs*)** (*Incendiado, Sangrado, Envenenado*) nunca aplican daño doble en el turno en que se infligen; siguen estrictamente su disparador (*al inicio* o *al final* del turno del afectado).
3. **Regla de No Apilamiento (Mismo Estado):** Un personaje no puede sufrir dos instancias simultáneas del **mismo** estado alterado (salvo aquellos que funcionan explícitamente por **acumulaciones**, como *Fatiga*, *Hipotermia* o *Insolación*). Si recibe una segunda aplicación de un estado activo (ej. volver a ser *Aturdido* o *Incendiado*), prevalece la instancia de mayor duración o dificultad de salvación, reiniciando su contador sin sumar sus dados de daño ni sus penalizaciones.
4. **Ruptura por Daño Directo (Rendimiento y Liberación):** Inspirado en las mecánicas de control de *World of Warcraft*, los estados de incapacidad total o pérdida de control severa (**Aturdido** y **Alteración Mental**) reaccionan ante el daño directo:
   * **Aturdido** se rompe automáticamente al recibir cualquier impacto de daño directo.
   * **Alteración Mental** otorga una tirada de salvación reactiva con **Ventaja** cada vez que el afectado recibe daño directo (el daño periódico o *DoTs* ya activos **no** disparan esta salvación).

---

## 2. Catálogo Oficial de Estados Alterados

Cada estado se rige estrictamente por cinco parámetros mecánicos: **Dificultad de salvación**, **Salvación**, **Ocurre cuando**, **Consecuencias** y **Tratar estado (Cómo salvarse)**.

---

### 1. Alteración Mental *(Unifica Miedo, Pánico, Locura, Paranoia y Embelesado)*

* **Dificultad de salvación:** Dificultad: $14$ (Base). Esta dificultad puede variar en función de la potencia del conjuro, el nivel del lanzador o modificadores de corrupción y Vacío.
* **Salvación:** $1\text{D}20 + \text{Voluntad} + \text{Resistencia a Pérdida de Control}$. Esta salvación puede variar en función de rasgos como *Inquebrantable* o *Mentalidad frágil*, o por efectos de aura.
* **Ocurre cuando:** El personaje es objetivo de hechizos psíquicos o de Sombras (como *Alarido psíquico* o *Horror psíquico*), presencia horrores cósmicos, sufre una crisis de fe severa o alcanza umbrales críticos de baja Cordura.
* **Consecuencias:** El jugador pierde el control total o parcial de sus acciones según la variante aplicada:
  * *Miedo / Pánico:* Huye despavorido alejándose de la fuente usando todo su movimiento disponible y sufre **Desventaja** en tiradas de defensa si queda acorralado.
  * *Locura / Paranoia:* Ataca con su arma o hechizo básico al objetivo más cercano (aliado o enemigo) sin distinguir bandos.
  * *Embelesado:* Considera al lanzador un aliado prioritario; es incapaz de atacarlo o dañarlo y gasta su turno en protegerlo o seguir sus órdenes simples no suicidas.
  * En todas sus variantes, el afectado no puede lanzar conjuros complejos ni ejecutar maniobras tácticas coordinadas.
* **Tratar estado (Cómo salvarse):** Al final de cada uno de sus turnos, el afectado repite la tirada de salvación. Además, **cada vez que recibe daño directo**, obtiene inmediatamente una tirada de salvación adicional con **Ventaja** (el daño periódico ya activo o *DoTs* no dispara esta salvación adicional). También puede disiparse al instante mediante magia purificadora (Luz Sagrada, Fe o Espíritu).

---

### 2. Aturdido

* **Dificultad de salvación:** Dificultad: $12$ (Base) en impactos físicos o $13$ (Base) en habilidades/hechizos específicos. Puede variar en función de la contundencia del golpe, el talento de *Brutalidad* del atacante o la potencia del conjuro.
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Resistencia a Aturdimientos}$. Puede variar a $1\text{D}20 + \text{Voluntad} + \text{Resistencia Mágica}$ si el origen es puramente arcano/psíquico, o por rasgos como *Cabezota* y *Zopenco*.
* **Ocurre cuando:** El personaje recibe un golpe contundente tras pifiar en defensa, es alcanzado por habilidades de control físico o mágico (como *Golpe en los riñones*, *Martillo de Justicia* o *Parálisis*), sufre una Herida Moderada o saca una pifia natural ($1$) en la tirada de iniciativa.
* **Consecuencias:** Incapacidad motora temporal. El personaje pierde su turno completo (acciones ofensivas, movimiento y acciones adicionales) y **no puede realizar tiradas de defensa**. Todo ataque dirigido contra un personaje aturdido **acierta automáticamente** sin necesidad de tirada de impacto, pero **no se considera golpe crítico** por el mero hecho de estar aturdido.
* **Tratar estado (Cómo salvarse):** El afectado tiene una tirada de salvación reactiva en el momento de recibir el efecto. Si falla, el estado dura $1\text{ turno}$ por defecto, pero **desaparece automáticamente en el instante en que recibe cualquier golpe de daño directo** (el choque adrenalínico rompe el estupor y le devuelve su capacidad de defensa frente a ataques posteriores). También puede purgarse mediante habilidades o conjuros de liberación.

---

### 3. Inmovilizado / Agarrado *(Unifica Enraizado y Agarrado)*

* **Dificultad de salvación:** Dificultad: $12$ (Base) o tirada enfrentada contra $1\text{D}20 + \text{Fuerza} + \text{Brutalidad}$ del captor. Puede variar según la resistencia de las raíces, redes o diferencias de tamaño y *Superfuerza*.
* **Salvación:** $1\text{D}20 + \text{Fuerza} + \text{Brutalidad}$ (para romper por fuerza bruta) o $1\text{D}20 + \text{Destreza} + \text{Acrobacias}$ (para escabullirse). Puede variar a $1\text{D}20 + \text{Inteligencia/Voluntad} + \text{Resistencia Mágica}$ si la atadura es puramente mágica o telequinética.
* **Ocurre cuando:** Un enemigo ejecuta con éxito la maniobra física de *Agarrar*, un druida o chamán conjura raíces o tierra atrapante, o el personaje cae en una red, cepo o trampa de hielo. *(Nota: El rasgo Veloz otorga inmunidad a este estado).*
* **Consecuencias:** La velocidad de movimiento del personaje se reduce a $0\text{ metros}$ (no puede desplazarse ni usar su movimiento gratuito). Sufre $-3$ **a Defensa Ágil** y **Desventaja en ataques con armas a 2 manos o a distancia** (si está físicamente agarrado). Puede seguir lanzando hechizos que no exijan desplazamiento ni gestos amplios o atacar con armas ligeras/de 1 mano.
* **Tratar estado (Cómo salvarse):** Gastando **1 Acción Ofensiva** en su turno para superar la tirada de salvación correspondiente, destruyendo físicamente las ataduras (ej. aplicar daño de **Fuego** sobre raíces o redes), derribando/empujando al captor o mediante hechizos de libertad de movimiento y cambio de forma druídica.

---

### 4. Derribado

* **Dificultad de salvación:** Dificultad: $12$ (Base) o tirada enfrentada contra la maniobra de *Empujar/Derribar* del atacante. Puede variar por terreno resbaladizo (hielo/aceite), ondas expansivas o diferencia de escala física.
* **Salvación:** $1\text{D}20 + \text{Fuerza} + \text{Resistencia a Derribos}$ (o $1\text{D}20 + \text{Destreza} + \text{Acrobacias}$ en superficies resbaladizas). Puede variar por rasgos como *Cabezota* o *Zopenco*.
* **Ocurre cuando:** El personaje falla una tirada de equilibrio en suelo resbaladizo, es empujado o barrido con éxito, sufre el impacto de una carga pesada o falla una salvación tras una caída.
* **Consecuencias:** El personaje cae al suelo. Los ataques cuerpo a cuerpo contra él tienen **Ventaja**, mientras que los ataques a distancia contra él sufren **Desventaja** (perfil reducido en el suelo). Sus propios ataques cuerpo a cuerpo desde el suelo se realizan con **Desventaja** y su movimiento queda limitado a arrastrarse ($1\text{ metro}$).
* **Tratar estado (Cómo salvarse):** Gastando la **mitad de su movimiento base** (o **1 Acción de Movimiento**) al inicio de su turno para ponerse en pie, siempre que no se encuentre simultáneamente *Inmovilizado* o *Aturdido*.

---

### 5. Incendiado

* **Dificultad de salvación:** Dificultad: $12$ (Base). Puede variar si las llamas proceden de aceite alquímico, fuego elemental intenso o fuego vil (DT $14 - 16$).
* **Salvación:** $1\text{D}20 + \text{Destreza} + \text{Acrobacias}$ (rodar por el suelo) o $1\text{D}20 + \text{Constitución} + \text{Resistencia al Calor}$.
* **Ocurre cuando:** El personaje es alcanzado por llamas directas, explosiones pirotécnicas, aceite ardiente o conjuros de Fuego con efecto de ignición.
* **Consecuencias:** Al inicio de cada uno de sus turnos, el personaje sufre automáticamente $1\text{D}6$ **de daño de Fuego** (ignora la mitigación de armaduras de tela o cuero no ignífugas). Si permanece encendido durante $3\text{ turnos}$ **consecutivos**, adquiere además el estado **Quemado**.
* **Tratar estado (Cómo salvarse):** Gastando **1 Acción** en su turno para rodar por el suelo y superar la salvación de *Acrobacias*, sumergiéndose en agua o nieve, o recibiendo cualquier hechizo de **Agua/Escarcha** o ráfaga de **Aire** intenso que extinga las llamas de inmediato.

---

### 6. Quemado *(Secuela Física de Fuego)*

* **Dificultad de salvación:** Dificultad: $14$ (Base). Puede variar según la extensión y profundidad de las quemaduras sufridas.
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Resiliencia}$. Puede variar a $1\text{D}20 + \text{Inteligencia/Sabiduría} + \text{Medicina}$ cuando es tratado por un sanador.
* **Ocurre cuando:** El personaje sobrevive a $3\text{ turnos}$ consecutivos de *Incendiado*, recibe daño masivo de Fuego o entra en contacto directo con lava, brasas mágicas o explosiones térmicas.
* **Consecuencias:** El dolor y la rigidez de los tejidos dañados aplican $-2$ **a todas las tiradas de Fuerza y Destreza** (incluyendo ataques físicos, acrobacias y defensas) y reducen en $-1$ **la mitigación de armadura** en la zona afectada hasta que las ampollas y heridas sean tratadas.
* **Tratar estado (Cómo salvarse):** No desaparece por sí solo durante el combate. Requiere recibir sanación mágica directa (Luz Sagrada, Naturaleza o Agua) o una intervención de **Medicina** con ungüentos y vendajes durante un **Descanso Corto o Largo**.

---

### 7. Envenenado / Enfermo

* **Dificultad de salvación:** Dificultad: $13$ (Base). Puede variar notablemente según la potencia de la toxina, ponzoña de pícaro o cepa de plaga (desde DT $10$ leve hasta DT $18$ letal).
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Resiliencia}$. Puede variar por resistencias o inmunidades raciales (como los *No-muertos* frente a venenos biológicos o los *Enanos* con resistencia natural).
* **Ocurre cuando:** El personaje es herido por armas emponzoñadas, picaduras de bestias venenosas, esporas tóxicas, nieblas de peste o ingiere sustancias contaminadas.
* **Consecuencias:** El personaje sufre **Desventaja en tiradas de ataque y habilidades físicas** y recibe $1\text{D}4$ **de daño de Putrefacción** al final de cada uno de sus turnos (o el efecto específico de la toxina indicada por el Máster, como ceguera temporal o entumecimiento).
* **Tratar estado (Cómo salvarse):** Superando la tirada de salvación de *Resiliencia* al final de su turno (los venenos potentes o plagas exigen acumular $2\text{ éxitos}$), consumiendo un **Antídoto** alquímico (**1 Acción Adicional**) o mediante conjuros de purificación (como *Purificar*, *Curar enfermedad* o magia de Luz/Naturaleza).

---

### 8. Sangrado

* **Dificultad de salvación:** Dificultad: $12$ (Base). Puede variar según la profundidad de la herida o si el arma posee filos dentados, sierra o ganchos.
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Fortaleza}$. Puede variar a $1\text{D}20 + \text{Inteligencia/Sabiduría} + \text{Medicina}$ al aplicar primeros auxilios.
* **Ocurre cuando:** El personaje recibe un impacto crítico de un arma cortante o perforante, ataques de garras/colmillos (como formas druídicas o huargen) o habilidades específicas de desgarro.
* **Consecuencias:** Al inicio de cada turno, el personaje pierde $1\text{D}4$ **Puntos de Vida** (hemorragia interna/externa que ignora la mitigación de armadura). Si el personaje realiza acciones de movimiento acelerado, carrera o acrobacias mientras sangra, el daño aumenta en $+1$ **adicional** ese turno.
* **Tratar estado (Cómo salvarse):** Gastando **1 Acción** para aplicar presión o un vendaje rápido (superando *Medicina* DT $12$), recibiendo cualquier fuente de **sanación mágica** que cierre la herida, o superando la salvación de *Fortaleza* tras $3\text{ turnos}$ de coagulación natural.

---

### 9. Ralentizado / Congelado Parcial

* **Dificultad de salvación:** Dificultad: $12$ (Base). Puede variar según la intensidad del conjuro de Escarcha/Agua o la densidad del terreno (nieve profunda, barro espeso).
* **Salvación:** $1\text{D}20 + \text{Fuerza} + \text{Atletismo}$ o $1\text{D}20 + \text{Constitución} + \text{Resistencia al Frío}$.
* **Ocurre cuando:** El personaje es impactado por magia de Escarcha o Agua, ondas de choque gravitatorias o se desplaza a través de terrenos embarrados o nevados.
* **Consecuencias:** La velocidad de movimiento del personaje se reduce a la **mitad**, pierde por completo su **movimiento gratuito** de $20\text{ metros}$ y sufre $-2$ **a Defensa Ágil**.
* **Tratar estado (Cómo salvarse):** Saliendo del área de efecto, superando la tirada de salvación al final de su turno o recibiendo un impacto/aura de calor o **Fuego** benigno que derrita la escarcha adherida.

---

### 10. Silenciado / Interrumpido

* **Dificultad de salvación:** Dificultad: $13$ (Base). Puede variar según la categoría del conjuro interrumpido o el talento del interceptor.
* **Salvación:** $1\text{D}20 + \text{Voluntad} + \text{Resistencia Mágica}$. Puede variar a $1\text{D}20 + \text{Constitución} + \text{Fortaleza}$ si el origen es un golpe físico directo en la garganta o tráquea.
* **Ocurre cuando:** Un conjurador recibe una habilidad de interrupción (como *Patada*, *Contrahechizo* o *Silencio*) mientras canaliza o lanza un hechizo de $2$ o más acciones, o entra en una zona de supresión arcana.
* **Consecuencias:** El hechizo que estaba canalizando queda **cancelado** (perdiendo las acciones invertidas, aunque **no** entra en enfriamiento si fue interrumpido antes de completarse, salvo que la habilidad indique bloqueo de escuela). Durante $1\text{ turno}$ completo, el afectado no puede lanzar hechizos con componente verbal.
* **Tratar estado (Cómo salvarse):** El bloqueo verbal dura $1\text{ turno}$ y desaparece automáticamente al iniciar su siguiente turno, o mediante disipación mágica de un aliado.

---

### 11. Fatiga *(Agotamiento Progresivo)*

* **Dificultad de salvación:** Dificultad: $12$ (Base). Esta dificultad incrementa en $+2$ por cada día adicional sin descanso o jornada de marcha forzada.
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Resiliencia}$. Puede variar en combates extenuantes, clima extremo o por venenos debilitantes.
* **Ocurre cuando:** El personaje pasa más de $24\text{ horas}$ sin dormir, comer o beber agua, realiza marchas forzadas, sufre climas extremos (*Hipotermia* o *Insolación*) o recibe drenajes mágicos de vigor.
* **Consecuencias:** Se mide por **acumulaciones** progresivas:
  * **1 acumulación:** $-1$ a todas las tiradas físicas y de percepción.
  * **2 acumulaciones:** Velocidad de movimiento reducida a la **mitad**.
  * **3 acumulaciones:** $-2$ a todas las tiradas de ataque, defensa y salvación.
  * **4 acumulaciones:** Puntos de Vida máximos reducidos a la **mitad** y merma en *Fortaleza* y *Resistencia Mágica*.
  * **5 acumulaciones:** Velocidad de movimiento reducida a $0\text{ metros}$ (incapacidad de desplazarse por sí mismo).
  * **6 acumulaciones:** **Colapso.** El personaje cae automáticamente en estado de **Pre-Muerte**.
* **Tratar estado (Cómo salvarse):** La fatiga natural **no se elimina con tiradas de dado**; requiere hidratarse, consumir raciones y descansar. Completar un **Descanso Corto** con agua y comida reduce $1\text{ acumulación}$; completar un **Descanso Largo** seguro reduce $2\text{ acumulaciones}$.

---

### 12. Pre-Muerte *(Estado Crítico de Supervivencia)*

* **Dificultad de salvación:** Dificultad: $15$ (Base). Esta dificultad puede variar en función de la masividad del daño excedente que redujo los Puntos de Vida a $0$ (ej. $+2$ por cada $5\text{ PV}$ de daño sobrante).
* **Salvación:** $1\text{D}20 + \text{Constitución} + \text{Fortaleza}$. Puede variar a $1\text{D}20 + \text{Inteligencia/Sabiduría} + \text{Medicina}$ cuando otro personaje intenta estabilizarlo.
* **Ocurre cuando:** Los Puntos de Vida (HP) del personaje llegan exactamente a $0$ (o alcanza $6\text{ acumulaciones}$ de *Fatiga*).
* **Consecuencias:** Incapacidad total. El personaje cae inconsciente al suelo, **pierde todo su Maná actual** (los usuarios de *Espíritu* conservan su reserva) y no puede realizar ninguna acción, movimiento ni defensa. Si no es estabilizado o sanado dentro de la misma sesión, el personaje pasa a estar **Muerto** de forma permanente.
* **Tratar estado (Cómo salvarse):** Un aliado debe aplicar conocimientos médicos (superando *Medicina* DT $15$ para estabilizarlo a $1\text{ PV}$), administrarle una poción de sanación o lanzarle un hechizo curativo. Al recuperar al menos $1\text{ PV}$, abandona *Pre-Muerte* y pierde su siguiente turno debido al estupor de reincorporación.

---

## 3. Matriz Rápida de Consulta y Sinergias Elementales

Para agilizar la resolución en mesa y reforzar las interacciones tácticas entre clases de *World of Warcraft*:

| Estado Alterado | Salvación Base | Daño / Penalizador Clave | Ruptura / Cura Rápida |
| :--- | :--- | :--- | :--- |
| **Alteración Mental** | $\text{VOL} + \text{Res. Pérdida Control}$ | Pérdida de control / huida / ataque errático | **Recibir daño directo (Salva con Ventaja)** / Purificación |
| **Aturdido** | $\text{CON} + \text{Res. Aturdimientos}$ | Pierde turno y defensa (golpes aciertan sin crítico) | **Cualquier golpe de daño directo lo rompe al instante** |
| **Inmovilizado / Agarrado** | $\text{FUE} + \text{Brutalidad}$ o $\text{DES} + \text{Acrobacias}$ | Movimiento $0\text{m}$, $-3$ Def. Ágil, Desventaja 2M/Dist. | **1 Acción** (salvarse), **Fuego** (raíces/redes) o Libertad |
| **Derribado** | $\text{FUE} + \text{Res. Derribos}$ | Melé enemigo con **Ventaja**, Distancia con **Desventaja** | **Mitad de movimiento** (1 Acción Mov.) para levantarse |
| **Incendiado** | $\text{DES} + \text{Acrobacias}$ | $1\text{D}6$ Fuego al inicio del turno ($3\text{ turnos} \rightarrow$ *Quemado*) | **1 Acción** (rodar), agua o magia de **Agua / Escarcha / Aire** |
| **Quemado** | $\text{CON} + \text{Resiliencia}$ | $-2$ a tiradas de $\text{FUE}/\text{DES}$ y $-1$ mitigación armadura | Sanación mágica directa o **Medicina** en Descanso |
| **Envenenado / Enfermo** | $\text{CON} + \text{Resiliencia}$ | **Desventaja** física + $1\text{D}4$ Putrefacción al final del turno | **Antídoto** (Acción Adicional), *Purificar* o salvar |
| **Sangrado** | $\text{CON} + \text{Fortaleza}$ | $1\text{D}4$ directo al inicio del turno ($+1$ si corre/acrobacia) | **1 Acción** (*Medicina* DT $12$) o cualquier sanación mágica |
| **Ralentizado** | $\text{FUE} + \text{Atletismo}$ o $\text{CON} + \text{Res. Frío}$ | Movimiento a la mitad, sin mov. gratuito, $-2$ Def. Ágil | Salir del área o recibir calor / **Fuego** benigno |
| **Silenciado** | $\text{VOL} + \text{Resistencia Mágica}$ | Cancela conjuro en curso y bloquea voz $1\text{ turno}$ | Automático al iniciar su siguiente turno o Disipar |
| **Fatiga** | $\text{CON} + \text{Resiliencia}$ | Escala de $1$ a $6$ acumulaciones ($6 = \text{Pre-Muerte}$) | Agua, raciones y **Descanso Corto ($-1$) / Largo ($-2$)** |
| **Pre-Muerte** | $\text{CON} + \text{Fortaleza}$ | Inconsciente, $0$ acciones, pierde Maná actual | *Medicina* DT $15$, poción o curación (pierde siguiente turno) |

### ⚖️ Notas de Interacción con Talentos de Resistencia
* **Umbral de Maestría ($+5$ o superior):** Poseer $+5$ o más en un talento de resistencia específico (como *Resistencia a Aturdimientos* o *Resistencia a Derribos*) anula automáticamente los efectos de esa categoría de $1\text{ turno}$ de duración y reduce a la mitad la duración de los efectos prolongados (mínimo $1\text{ turno}$).
* **Umbral de Vulnerabilidad ($-5$ o inferior):** Poseer $-5$ o menos aplica **Desventaja** en todas las tiradas de salvación contra dicha condición.