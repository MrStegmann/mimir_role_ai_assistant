# ⚔️ Guía Oficial de Combate (v1.0)

Esta guía unifica, estructura y equilibra las reglas de enfrentamiento táctico. El sistema está diseñado bajo una filosofía dinámica inspirada en el combate simultáneo en entornos 3D, priorizando la fluidez de acción y la gestión inteligente de recursos.

---

## 1. Iniciativa y Orden de Turnos

Cuando comienza un combate, todos los personajes involucrados (jugadores y PNJs) lanzan **$1\text{D}100$** (más modificadores aplicables) para determinar el orden de actuación de mayor a menor.

* **Crítico Natural en Iniciativa ($100$):** El personaje reacciona con una velocidad sobrehumana y podrá realizar **dos ataques** durante su primer turno (en lugar del límite habitual de uno).
* **Pifia Natural en Iniciativa ($1$):** El personaje sufre **Aturdimiento por Iniciativa**, quedando incapaz de realizar ninguna acción durante todo su primer turno.

---

## 2. Resolución de Turnos, Estados y Enfriamientos (CD)

Para mantener la claridad cronológica en la mesa, todos los efectos temporales siguen esta secuencia estricta:

1. **Daño o Efecto en el Tiempo (DoT / HoT):** Se resuelve **al final del turno** del personaje afectado. Si el personaje logra purgar o eliminar el estado antes de concluir su turno, no sufrirá su efecto.
   * *Excepción por turno resuelto:* Si un personaje recibe un efecto en el tiempo cuando ya ha finalizado su turno en la ronda actual, se le aplicará inmediatamente el primer pulso de daño o efecto.
2. **Estados de Pérdida de Control:** Los estados que anulan la voluntad o capacidad de actuar (*Aturdimiento, Miedo, Control Mental*) se aplican de forma **inmediata** en el instante en que ocurren. Si el objetivo ya resolvió su turno en esa ronda, el efecto bloqueará su siguiente turno.
3. **Tiempos de Reutilización (Cooldown / CD):** La cuenta regresiva de cualquier hechizo, habilidad u objeto comienza a partir del **turno siguiente** a su lanzamiento, reduciéndose en $1$ unidad **al final de cada turno** del personaje.

---

## 3. Distancias, Alcance y Rango Efectivo de Acción

Dado que el combate transcurre en un espacio tridimensional dinámico, las distancias expresadas en metros funcionan como una abstracción táctica para agilizar el posicionamiento y evitar que los jugadores desperdicien turnos enteros por ajustes mínimos de distancia.

### Rango Efectivo de Acción ($< 10\text{ metros}$)
Se considera **Rango Efectivo de Acción** a un margen de gracia de **$10\text{ metros}$** entre el personaje y su punto óptimo de actuación. Si el objetivo ya se encuentra dentro de este margen, el personaje **no necesita gastar una acción de movimiento** para interactuar o atacar.

* **Combatientes Cuerpo a Cuerpo:** Deben encontrarse a $10\text{ metros}$ o menos del objetivo para actuar directamente sin gastar acción de movimiento.
* **Combatientes a Distancia y Lanzadores de Hechizos:** El Rango Efectivo cubre cualquier distancia desde el cuerpo del lanzador hasta su alcance máximo, más un margen de gracia de $10\text{ metros}$ por encima de dicho alcance máximo (por ejemplo, para un mago con alcance base de $30\text{ metros}$, estar entre $0$ y $40\text{ metros}$ se considera dentro de su Rango Efectivo).
* **Fuera de Rango:** Si la distancia excede el Rango Efectivo, el personaje **deberá gastar obligatoriamente una acción de movimiento** para acercarse antes de poder ejecutar su acción.

### Tabla de Alcances de Referencia
Para evitar situaciones inverosímiles en el campo de batalla, el Máster emplea los siguientes alcances máximos de referencia:
* **Escopetas:** $10\text{ metros}$.
* **Hechizos estándar, pistolas y arcos cortos:** $30\text{ metros}$.
* **Arcos largos:** $40\text{ metros}$.
* **Rifles de precisión:** $50\text{ metros}$.

---

## 4. Estructura del Turno: Fase Ofensiva

Cada turno representa un intercambio simultáneo donde los combatientes atacan y sus objetivos reaccionan defendiéndose. Durante su turno ofensivo, todo personaje dispone de **2 Acciones Principales** y acceso a **Acciones Adicionales**. El turno concluye al agotar las acciones o al decidir finalizarlo voluntariamente.

### Acciones Principales (Coste: 1 Acción salvo indicación)

* **Atacar (Límite: 1 vez por turno):**
  * Incluye cualquier acción dañina directa: golpes con armas, hechizos de daño, habilidades ofensivas, objetos explosivos, armas arrojadizas o arrojar a un enemigo desde grandes alturas.
  * *Excepciones:* Las aptitudes heroicas específicas o empuñar dos armas (que permite realizar dos golpes dentro de una única acción de ataque).
  * *Daño Indirecto:* Usar el entorno, colocar trampas o emplear habilidades que provoquen que el enemigo se dañe a sí mismo **no** consumen el límite de ataque del turno.
* **Movimiento:**
  * **Desplazamiento Base (1.ª vez en el turno):** Gastando $1$ acción, el personaje avanza **$20\text{ metros}$** de forma automática sin necesidad de tirada (sujeto a penalizadores por armadura pesada o terrenos).
  * **Desplazamiento Forzado (2.ª vez en el turno):** Si desea volver a moverse gastando su segunda acción, deberá superar una tirada de **$1\text{d}20 + \text{Fuerza} + \text{Atletismo}$**:
    * *Pifia Natural ($1$):* No logra avanzar ($0\text{ metros}$).
    * *Resultado $2 - 9$:* Avanza **$10\text{ metros}$**.
    * *Resultado $\ge 10$:* Avanza **$20\text{ metros}$**.
    * *Crítico Natural ($20$):* Avanza **$30\text{ metros}$**.
* **Acciones Físicas:** Maniobras tácticas que no buscan infligir daño directo:
  * **Agarrar:** Tirada enfrentada de $1\text{d}20 + \text{Fuerza} + \text{Brutalidad}$ contra $1\text{d}20 + \text{Destreza} + \text{Acrobacias}$ o $1\text{d}20 + \text{Fuerza} + \text{Brutalidad}$ (el defensor usa su mayor bonificador). Levantar objetos pesados requiere superar una dificultad fijada por el Máster; arrojar a un objetivo agarrado cuenta como una acción de *Atacar*.
  * **Empujar:** Misma tirada enfrentada que *Agarrar*. Un empujón exitoso desplaza al objetivo e impide que este realice **Ataques de Oportunidad**.
  * **Escalar y Saltar:** Requiere tirada de $1\text{d}20 + \text{Fuerza} + \text{Atletismo}$.
  * **Desarmar:** Tirada enfrentada de $1\text{d}20 + \text{Destreza} + \text{Juego de Manos}$ contra $1\text{d}20 + \text{Destreza} + \text{Juego de Manos}$ para arrebatar el arma al rival.
* **Lanzar Hechizos / Usar Habilidades:** Consumen las acciones y recursos (*Maná, Espíritu o Cordura*) estipulados en la ficha de cada poder. Los conjuros de **3 acciones** se resuelven mediante *Lanzamiento Prolongado* ($1$ acción en el turno actual y culminan al inicio del siguiente turno; recibir daño antes de completarlos interrumpe el lanzamiento sin gastar el recurso ni activar el enfriamiento).
* **Reincorporarse:** Permite eliminar el estado *Derribado*. No requiere tirada salvo que exista peso encima (en cuyo caso pide $1\text{d}20 + \text{Fuerza} + \text{Brutalidad}$). Levantarse frente a un enemigo a melé provoca un **Ataque de Oportunidad**.
* **Guardia (Límite: 1 vez por turno):** El personaje adopta una postura defensiva, ganando un bonificador de **$+2$ a la defensa** contra el siguiente ataque que reciba. El efecto se pierde al recibir dicho ataque o si el personaje se mueve.
* **Disparo de Precisión (Límite: 1 vez por turno):** Otorga un bonificador de **$+2$ al próximo ataque a distancia**. Solo puede ejecutarse si no hay ningún enemigo dentro del Rango Efectivo cuerpo a cuerpo del tirador.

---

## 5. Fase Defensiva (Balance v1.0)

Durante la fase defensiva, los personajes pueden y deben defenderse de **cada ataque** dirigido contra ellos. A diferencia de las acciones físicas de defensa, el uso de magia protectora está sujeto a un estricto control de ritmo y recursos para equilibrar a los lanzadores frente a los combatientes marciales.

### A. Defensa Física (Ilimitada frente a cada ataque)
El defensor debe declarar explícitamente qué estilo emplea antes de lanzar su dado contra cada impacto:
* **Defensa Robusta:** *Bloquear con escudo* o *Parar con arma*.
  * *Uso de Escudo:* El escudo solo absorbe daño y pierde durabilidad si el jugador declara explícitamente que bloquea con él. Si no lo usa en una parada con arma, el escudo permanece intacto.
* **Defensa Ágil:** *Esquivar* o *Desviar*.
* **Indefensión Voluntaria:** Un personaje puede declarar que no se defiende, recibiendo automáticamente los dados de daño del atacante.

### B. Hechizos Defensivos (Regla de Balance v1.0)
Los usuarios mágicos dependen de sus reservas de *Maná, Espíritu o Cordura* para desplegar barreras reactivas. Para evitar abusos o penalizaciones injustas por azar, se aplican las siguientes normas:
1. **Etiqueta Obligatoria:** Solo pueden emplearse hechizos (de categoría *Truco, Rápido o Básico*) que especifiquen expresamente *"Puede usarse en defensa"*, siempre que se disponga del recurso necesario y el conjuro no esté en tiempo de recarga.
2. **Límite de Uso por Turno Defensivo:** Los hechizos defensivos **solo se pueden utilizar una ($1$) vez durante el turno de defensa** (es decir, una única activación reactiva por ronda defensiva, independientemente de cuántos ataques reciba el personaje).
3. **Persistencia tras el Éxito:** Si el hechizo defensivo tiene **éxito** en proteger al personaje o resolver su tirada defensiva, el conjuro **permanece activo con normalidad** para las siguientes defensas de esa misma ronda y durante los turnos posteriores estipulados en su duración, iniciando su enfriamiento habitual.
4. **Exención de Enfriamiento (CD) tras el Fallo:** Si la defensa ejecutada mediante el hechizo **falla** (por ejemplo, el ataque supera la tirada o rompe la conjuración antes de desplegarse), el hechizo **no entra en tiempo de reutilización (CD)**, permitiendo al lanzador volver a intentarlo en futuras rondas siempre que le resten recursos mágicos.

### C. Habilidades Defensivas e Intercepción
* **Habilidades Defensivas:** Pueden usarse en reacción siempre que posean la etiqueta *"Puede usarse en defensa"* y no estén en enfriamiento.
* **Interceptar (Límite: 1 vez por turno):** Un aliado situado dentro del Rango Efectivo de Acción puede declarar que interpone su cuerpo para recibir un ataque dirigido a otro compañero. Debe declararse **antes** de que el objetivo original tire su defensa. El interceptor asume el ataque y debe defenderse por sí mismo.

---

## 6. Acciones Adicionales (Gratuitas)

Son maniobras rápidas que **no consumen acciones principales**. Un personaje puede ejecutar varias acciones adicionales distintas en su turno, pero cada tipo está limitado a **1 vez por turno**:

* **Percepción Física:** Tirada de $1\text{D}20 + \text{Sabiduría} + \text{Percepción}$ para detectar amenazas ocultas o detalles del entorno (distancia base de referencia: $200\text{ metros}$).
* **Percepción Mágica:** Tirada de $1\text{D}20 + \text{Inteligencia} + \text{Percepción Mágica}$ para identificar auras o conjuros activos.
* **Retrasar Turno (1 vez por combate):** En el primer turno de combate, el personaje puede ceder su puesto de iniciativa para actuar al final de la ronda. A partir del segundo turno, recuperará su orden original.
* **Intercambio (1 vez por turno):** Entregar un objeto a un aliado adyacente es automático. Si se lanza a distancia:
  * *Menor a $10\text{ metros}$:* Automático (sin tirada).
  * *Mayor a $10\text{ metros}$:* Requiere $1\text{d}20 + \text{Destreza} + \text{Armas a distancia ligeras}$ (objetos ligeros) o $1\text{d}20 + \text{Fuerza} + \text{Armas a distancia pesadas}$ (objetos pesados).
* **Pedir Acción / Avisar a un Aliado (1 vez por turno y jugador):** Permite solicitar a un compañero que aún conserve acciones sin gastar en la ronda actual que ejecute una acción inmediata (como salir de un área de efecto antes de que detone un conjuro aliado).
* **Acciones Especiales de Evento:** Maniobras contextuales habilitadas por el Máster según la escena narrativa.

---

## 7. Críticos, Pifias y Maniobras Especiales

Solo los resultados naturales en el dado de veinte caras ($20$ puro o $1$ puro, sin sumar modificadores) activan estas resoluciones extremas:

| Tirada Atacante | Tirada Defensor | Resolución Mecánica |
| :--- | :--- | :--- |
| **Crítico Natural ($20$)** | **Normal** | El ataque impacta y aplica daño crítico. |
| **Normal / Crítico ($20$)** | **Crítico Natural ($20$)** | **La defensa siempre gana.** Si el ataque era normal, el defensor ejecuta un **Contraataque inmediato**. |
| **Crítico Natural ($20$)** | **Pifia Natural ($1$)** | **Supercrítico:** El atacante inflige automáticamente el **daño máximo posible** de sus dados y provoca una *Herida Grave*. |
| **Pifia Natural ($1$)** | **Crítico Natural ($20$)** | **Supercontraataque:** El defensor esquiva o bloquea magistralmente y ejecuta un contraataque con un bonificador de **$+5$ al impacto**. |
| **Pifia Natural ($1$)** | **Pifia Natural ($1$)** | **Gana la Defensa:** Aunque ambos fallan aparatosamente, el ataque no logra conectar. |

### Doble Empuñadura
Empuñar un arma en cada mano permite efectuar **dos golpes dentro de una única acción de ataque**, lanzando un dado de impacto y daño independiente por cada mano (el defensor también deberá defenderse de ambos impactos). Solo pueden usarse así armas con la propiedad *Doble Empuñadura* (o los puños desarmados bajo penalización de *Combate Ágil*).

| Estilo de Armas | Penalización Mano Dominante | Penalización Mano Secundaria |
| :--- | :---: | :---: |
| **Combate Ágil** | $-1$ | $-3$ |
| **Precisión** | $-2$ | $-4$ |
| **Combate 1 Mano** | $-4$ | $-6$ |
| **Combate 2 Manos** | $-5$ | $-7$ |

*(Nota: Las armas de 2 manos sufren esta penalización incluso al usarse individualmente; los talentos Ambidiestro Ágil y Ambidiestro Robusto mitigan o anulan estos penalizadores).*

### Ataques de Oportunidad
Se desencadenan fuera de turno cuando un combatiente baja la guardia dentro del rango cuerpo a cuerpo de un enemigo que lo tenga en su línea de visión. Todos los enemigos que cumplan las condiciones pueden atacar siguiendo el orden de iniciativa.
* **Provocan Ataque de Oportunidad:** Lanzar un hechizo *Básico* o *Potente* a melé; dar la espalda o huir dejando de mirar al oponente; recargar armas a distancia pesadas cuerpo a cuerpo; o reincorporarse del suelo frente a un enemigo.
* **No Provocan Ataque de Oportunidad:** Estar flanqueado; o haber gastado previamente una acción exitosa de *Empujar* o *Derribar* sobre el enemigo antes de retirarse.

### Emboscadas
Maniobras exclusivas de **cuerpo a cuerpo** ejecutables únicamente si el atacante permanece completamente oculto y sin haber sido detectado previamente (volverse invisible en mitad de un combate tras haber sido visto **no** habilita una emboscada).
1. Se resuelve una tirada enfrentada de **Sigilo contra Percepción**. Si el atacante pierde, el modo emboscada se cancela (el ataque pasa a ser un golpe normal defendible).
2. Si mantiene el sigilo y alcanza al objetivo, lanza **$1\text{D}20 + \text{Destreza}$**:
   * **Crítico Natural ($20$):** Muerte instantánea del objetivo (el emboscado tiene derecho a una tirada de Salvación; si también saca un Crítico Natural, sobrevive y recibe daño normal).
   * **Resultado $> 10$:** Inflige daño crítico si utiliza armas finas, o daño normal con otro tipo de armas.
   * **Resultado $< 10$:** Inflige daño normal con armas finas, o la mitad del daño con otras armas.
   * **Pifia Natural ($1$):** La emboscada fracasa por completo ($0$ de daño).

---

## 8. Modificadores Tácticos, Tamaño y Terreno

### Ventajas, Desventajas y Situaciones de Combate
* **Tirar con Ventaja:** Lanzas $2\text{D}20$ y conservas el resultado **más alto**.
* **Tirar con Desventaja:** Lanzas $2\text{D}20$ y conservas el resultado **más bajo**.
* **Flanqueo:** Cuando dos o más aliados rodean a un mismo objetivo desde flancos opuestos, todos los atacantes involucrados tiran con **Ventaja**.
* **Derribado:** Quien está en el suelo tira con **Desventaja** en defensa, y sus atacantes cuerpo a cuerpo tiran con **Ventaja**.
* **Posición Elevada (Altura):** Estar por encima del objetivo otorga **Ventaja** en defensa (y bonificadores a distancia con el talento *Centinela*).
* **Ataque por la Espalda:** El atacante tira con **Ventaja** y el defensor con **Desventaja**.
* **Oscuridad / Visibilidad Reducida:** Aplica un penalizador fijo de **$-5$ al Ataque**, **$-5$ a la Defensa** y **$-5$ a la Percepción visual**.
* **Diferencia de Tamaño y Fuerza:** Cuando existe una disparidad física abismal (ej. un Gnomo bloqueando con *Defensa Robusta* el golpe de un Tauren o un Orco), incluso una defensa exitosa o crítica provocará que el defensor de menor tamaño acabe **Derribado** por la pura inercia del impacto.
* **Debilidades y Vulnerabilidades:** Explotar una *Debilidad* suma **$+2$ al daño/efecto** recibido; explotar una *Vulnerabilidad* suma **$+4$ al daño/efecto** y puede desencadenar estados alterados adicionales a criterio del Máster.

### Terrenos Adversos y Fatiga
* **Suelo Embarrado:** Reduce el movimiento a la mitad y anula el movimiento automático gratuito (todo desplazamiento exige tirada de *Atletismo*).
* **Suelo Resbaladizo:** Exige superar una tirada de $1\text{d}20 + \text{Destreza} + \text{Acrobacias}$ para cualquier movimiento, acrobacia o defensa; fallar anula la acción y deja al personaje **Derribado**.
* **Suelo Putrefacto:** Todo ser vivo (excluyendo al nigromante y a los no-muertos) está protegido durante sus $2$ primeros turnos en la zona; a partir del **inicio de su 3.º turno consecutivo** dentro del *Suelo Putrefacto*, sufre automáticamente **$1\text{ punto}$ de daño directo** (ignora armadura) y pierde **$1\text{ punto}$ de todos sus atributos y talentos** (hasta un mínimo de $0$) al final de cada turno que siga dentro.
* **Clima Extremo (Frío / Calor):** Exige tiradas periódicas de $1\text{d}20 + \text{Constitución} + \text{Resistencia (Frío/Calor)}$. Cada fallo suma $1$ acumulación de *Hipotermia* o *Insolación*; alcanzar **$5$ acumulaciones** provoca la muerte.
* **Fatiga:** La falta prolongada de descanso, agua o alimento aplica un penalizador acumulativo de **$-1$ a todas las tiradas** por cada periodo transcurrido, pudiendo causar la muerte si se ignora indefinidamente.