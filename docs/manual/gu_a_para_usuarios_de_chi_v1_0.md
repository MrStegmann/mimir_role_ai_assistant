# ☯️ Guía para Usuarios de Chi (v1.0)

El **Chi** es el poder desatado del espíritu interior del personaje. A diferencia de la magia arcana (que moldea fórmulas externas) o la elemental (que negocia con fuerzas naturales), el Chi nace de la armonía entre el cuerpo, la mente y el alma. Sin embargo, dominar este flujo requiere un estado **Zen** de consciencia y una profunda comprensión del *Yo* para canalizarlo con eficiencia.

---

## 1. Ecosistema de Recursos: Espíritu y Voluntad

Los usuarios de Chi utilizan el **Espíritu** como combustible espiritual (nunca Maná ni Cordura) y escalan sus técnicas mediante el atributo **Voluntad** y el talento **Chi**:

* **Reserva Máxima de Espíritu:** Base de **5 puntos** (categoría *Novato*) o **10 puntos** (categoría *Normal*), sumando **+1 al Espíritu máximo por cada punto de Voluntad (VOL)**.
* **Persistencia ante la Pre-muerte:** Al entrar en estado de *Pre-muerte* ($0\text{ PV}$), el personaje **NO pierde su Espíritu** acumulado.
* **Sin Regeneración Pasiva ni Fatiga Mágica:** El Espíritu no se regenera automáticamente al pasar turno en combate ni permite quemar Puntos de Vida al llegar a $0$. Si tu Espíritu se agota por completo, no podrás activar técnicas ni hechizos que consuman recurso hasta meditar.

### Recuperación de Espíritu: La Meditación
Para restaurar sus reservas y exprimir su potencial, el usuario de Chi debe realizar **meditaciones** que alineen su mente con su energía interior:

1. **Elección del Entorno:** Se debe escoger preferiblemente un lugar tranquilo y armonioso. Meditar en entornos ruidosos, hostiles o caóticos añade una **Dificultad (CD) EXTRA** a la tirada de concentración, determinada por el Máster según el ambiente (referencia base: **CD 10** en entorno calmo, **CD 13–15+** en zonas ruidosas o de combate).
2. **Prueba de Concentración:** El personaje realiza una tirada de **$1\text{d}20 + \text{Voluntad} + \text{Chi}$** frente a la dificultad establecida.
3. **Cantidad Recuperada:** Si supera la dificultad, logra armonizarse y recupera una cantidad de puntos de Espíritu igual a una tirada equivalente a su **nivel/dado de Chi** (con un mínimo de **$1\text{d}4$** si su puntuación de Chi es inferior).

#### ⚖️ Balance v1.0: Tiempo y Uso de la Meditación
* **En Combate (Meditación Breve):** Meditar en pleno enfrentamiento consume **1 Acción Principal** (o **2 Acciones** si el Máster dictamina que el caos exige inmersión profunda), queda sujeta al penalizador por ruido del combate y se interrumpe automáticamente si el personaje recibe daño antes de su siguiente turno.
* **Fuera de Combate:** Una sesión de meditación tranquila dura aproximadamente **10 minutos** y puede repetirse mientras el entorno permanezca seguro.

---

## 2. El Karma: La Balanza entre Qi, Zen y Sha

El rendimiento y la afinidad de las artes de Chi están directamente ligados al estado moral y emocional del personaje, medido a través de su **Karma**. El Karma permanece estático en su puntuación actual a menos que las acciones del personaje lo alteren.

* **Karma Positivo (Qi):** Representa la serenidad, la compasión y la preservación. Otorga bonificaciones a las habilidades y hechizos de Chi afines al **Qi** y penaliza los afines al *Sha*. Al alcanzar el nivel máximo de Qi (**20**), los poderes de karma negativo quedan totalmente inaccesibles.
* **Estado Zen (Equilibrio — 0):** El centro absoluto. Permite utilizar tanto habilidades de **Qi** como de **Sha** sin penalizaciones, aunque sin recibir bonificadores kármicos adicionales. Algunas artes supremas exigen permanecer en este punto de equilibrio.
* **Karma Negativo (Sha):** Representa la pasión desatada, la ira y la letalidad. Otorga bonificaciones a las habilidades y hechizos de Chi afines al **Sha** y penaliza los afines al *Qi*. Al alcanzar el nivel máximo de Sha (**20**), los poderes de karma positivo quedan totalmente inaccesibles.

> **Nota Importante:** Que el karma negativo se denomine *Sha* no implica que el personaje esté siendo corrompido, poseído ni dominado por entidades oscuras; es simplemente la nomenclatura tradicional utilizada para representar las energías e intenciones negativas o destructivas.

### Tabla Oficial de Escala de Karma

| Alineación | Puntuación | Efecto en Habilidades de Qi | Efecto en Habilidades de Sha | Acceso a Poderes |
| :--- | :---: | :---: | :---: | :--- |
| **Sha (Máximo)** | **20** | *Inaccesible* | **+5 Sha** | Solo **Sha** y **Zen** |
| **Sha** | **16** | $-4\text{ Qi}$ | $+4\text{ Sha}$ | Todos disponibles |
| **Sha** | **12** | $-3\text{ Qi}$ | $+3\text{ Sha}$ | Todos disponibles |
| **Sha** | **8** | $-2\text{ Qi}$ | $+2\text{ Sha}$ | Todos disponibles |
| **Sha** | **4** | $-1\text{ Qi}$ | $+1\text{ Sha}$ | Todos disponibles |
| **Zen (Equilibrio)** | **0** | Sin bonificador ($0$) | Sin bonificador ($0$) | **Sha y Qi disponibles** |
| **Qi** | **4** | $+1\text{ Qi}$ | $-1\text{ Sha}$ | Todos disponibles |
| **Qi** | **8** | $+2\text{ Qi}$ | $-2\text{ Sha}$ | Todos disponibles |
| **Qi** | **12** | $+3\text{ Qi}$ | $-3\text{ Sha}$ | Todos disponibles |
| **Qi** | **16** | $+4\text{ Qi}$ | $-4\text{ Sha}$ | Todos disponibles |
| **Qi (Máximo)** | **20** | **+5 Qi** | *Inaccesible* | Solo **Qi** y **Zen** |

#### ⚖️ Balance v1.0: Aplicación de los Bonificadores Kármicos
Para evitar desajustes matemáticos en las tiradas de ataque o daño, se establecen las siguientes reglas de aplicación:
1. **Naturaleza del Bonificador:** Los valores de la tabla ($+1$ a $+5$, o $-1$ a $-4$) se suman o restan como **modificadores planos** a la tirada de lanzamiento/impacto ($1\text{d}20 + \text{VOL} + \text{Chi}$) y a la magnitud de efecto (daño o sanación) de las técnicas que posean explícitamente la etiqueta **[Afinidad: Qi]** o **[Afinidad: Sha]**.
2. **Técnicas Neutrales (Zen):** Las habilidades con etiqueta **[Afinidad: Zen]** nunca reciben bonificadores ni penalizaciones por la escala de Karma, funcionando siempre con su valor base.
3. **Movimiento en la Escala:** La escala funciona como una única barra continua desde **20 Sha** hasta **20 Qi** pasando por **0 (Zen)**. Si tienes **4 Qi** y ganas **+1 Sha**, tu puntuación baja a **3 Qi** (acercándote al centro Zen antes de cruzar hacia el lado Sha).

---

## 3. Variación del Karma y Combate No Letal

El Karma aumenta o disminuye en función de las decisiones del personaje y de las emociones que guían sus actos:

### Factores que Aumentan el Sha (+1 Sha / -1 Qi)
Si el personaje se deja llevar o es influenciado por emociones negativas (**Ira, Miedo, Envidia, Codicia, Venganza, Soberbia o Mentiras**), su puntuación de **Sha aumenta en 1** (o se reduce su Qi en 1) por cada ocasión relevante:
* **Letalidad en combate:** Intentar matar o rematar a un enemigo derrotado al finalizar un combate se considera un acto impulsado por emociones negativas, desplazando el karma hacia el *Sha*.
* **Crueldad:** El desmembramiento, tortura o ensañamiento contra enemigos se considera una acción de karma negativo.

### Factores que Aumentan el Qi (+1 Qi / -1 Sha)
Si el personaje actúa guiado por emociones positivas (**Serenidad, Valor, Altruismo, Generosidad, Compasión, Humildad o Sinceridad**), su puntuación de **Qi aumenta en 1** (o se reduce su Sha en 1) por cada ocasión relevante:
* **Clemencia en combate:** Tratar de evitar la muerte de un enemigo al final de un combate (incapacitándolo o estabilizándolo) aumenta el karma positivo.

#### ⚖️ Balance v1.0: Límites de Variación por Escena
* **Control de Abusos ("Farmeo de Karma"):** Para evitar que un jugador repita acciones triviales fuera de contexto (como regalar monedas o decir verdades obvias en bucle) para subir su Qi artificialmente, las variaciones emocionales fuera de combate están limitadas a un máximo de **1 punto por escena narrativa** a criterio del Máster.
* **Resolución al Final del Combate:** En combate, la variación por letalidad o clemencia se evalúa **una vez por enfrentamiento** según la actitud general del personaje hacia los enemigos vencidos (salvo actos extremos de crueldad o sacrificio heroico).

### Guía de Puntos Vitales (Incapacitación No Letal)
Para neutralizar a un oponente sin matarlo y preservar o aumentar el Karma positivo (**Qi**), el usuario de Chi puede dirigir sus golpes a **puntos vitales**: zonas anatómicas que, al ser impactadas con precisión, provocan dolor intenso, inmovilización temporal o pérdida del conocimiento.

* **Cabeza:** Ojos, sienes, nariz y mandíbula.
* **Tronco:** Plexo solar, hígado, riñones, zona de las axilas y clavícula.
* **Extremidades:** Testículos, cuádriceps y rodillas, entre otros.

#### ⚖️ Balance v1.0: Regla Mecánica de Golpe a Punto Vital
* **Declaración Previa:** Antes de realizar un ataque cuerpo a cuerpo (desarmado o con arma contundente/bastón), el jugador puede declarar que busca **incapacitar mediante puntos vitales**.
* **Efecto en Combate:** Si este golpe reduce los Puntos de Vida del objetivo a **0**, el enemigo **no entra en estado de Pre-muerte letal**, sino que cae **Inconsciente y estable** durante $10\text{ minutos}$ (evitando el aumento de *Sha* y habilitando la ganancia de **+1 Qi** al finalizar el combate).

---

## 4. Combate: El Chi Cuerpo a Cuerpo

Un usuario de Chi puede infundir su energía espiritual en su cuerpo o en sus armas para potenciar sus golpes. A elección del jugador, esto permite utilizar el talento **Chi** (Voluntad) como bonificador de daño en sus tiradas de daño en lugar del talento marcial correspondiente.

### Reglas de Activación y Coste
* **Coste de Espíritu:** **2 puntos de Espíritu** por cada categoría de combate potenciada.
* **Coste de Acciones:** **1 Acción Principal** por cada categoría que se desee potenciar. Si un personaje quisiera tener potenciadas las 4 categorías simultáneamente, debería invertir un total de **4 acciones** (y 8 puntos de Espíritu).

### Categorías de Potenciación
1. **Sin armas (Combate Desarmado):** Gastas **1 acción** y **2 de Espíritu** para usar **Chi** como bonificador de daño en lugar de *Brutalidad* o *Acrobacias*.
2. **Armas finas (Combate Ágil):** Gastas **1 acción** y **2 de Espíritu** para usar **Chi** como bonificador de daño en lugar de *Armas finas / Combate ágil*.
3. **Armas de 1 mano:** Gastas **1 acción** y **2 de Espíritu** para usar **Chi** como bonificador de daño en lugar de *Armas de 1 mano*.
4. **Armas de 2 manos:** Gastas **1 acción** y **2 de Espíritu** para usar **Chi** como bonificador de daño en lugar de *Armas de 2 manos* (incluyendo el *Bastón*).

#### ⚖️ Balance v1.0: Duración y Sinergias del Chi Cuerpo a Cuerpo
Para garantizar la viabilidad táctica de invertir 1 acción y 2 de Espíritu, se aplican las siguientes reglas:
1. **Duración de la Potenciación:** Una vez activada, la canalización sobre esa categoría permanece activa durante **todo el combate actual** (o hasta que el personaje entre en *Pre-muerte* o decida disiparla), sin necesidad de volver a gastar acciones ni Espíritu en cada turno.
2. **Sustitución de Impacto y Daño:** Mientras la potenciación esté activa en una categoría, el usuario de Chi puede utilizar **Voluntad + Chi** tanto en la **tirada de impacto** como en el **bonificador de daño** de esa arma o estilo desarmado (manteniendo la coherencia con el *Bastón* y el talento *Chi* de la ficha).
3. **Tipo de Daño Espiritual:** Los ataques cuerpo a cuerpo potenciados con Chi siguen infligiendo el tipo de daño físico del arma o puño (Contundente, Cortante o Perforante), pero se consideran **ataques mágicos/espirituales** a efectos de superar resistencias contra armas no mágicas.

---

## 5. Construcción Recomendada del Usuario de Chi

Para optimizar la sinergia de un artista marcial o monje dentro del sistema del *Gran Libro de las Cosas*:

* **Atributos Prioritarios:**
  1. **Voluntad (Talento: Chi):** Atributo rector. Determina tu Espíritu máximo, tu capacidad de meditación, el éxito de tus artes de Chi y el daño de tus ataques potenciados.
  2. **Destreza (Talentos: Defensa Ágil y Acrobacias):** Esencial para esquivar ataques sin depender de armaduras pesadas, maniobrar en el campo de batalla y ejecutar golpes no letales.
  3. **Constitución (Talentos: Fortaleza y Resistencias):** Necesaria para sobrevivir en primera línea cuerpo a cuerpo y resistir aturdimientos o derribos.
* **Rasgos Positivos Recomendados:**
  * **Espiritual (Chi):** Suma $+1$ por nivel al talento *Chi* y, a **nivel 3**, reduce en $1$ el coste de Espíritu de tus técnicas (rebajando también la potenciación cuerpo a cuerpo de 2 a **1 punto de Espíritu**).
  * **Ágil / Veloz:** Potencian tu *Defensa Ágil*, *Acrobacias* y te hacen inmune a agarres o enraizados.
  * **Inquebrantable:** Mejora tu *Resistencia a la Pérdida de Control*, ayudándote a mantener la serenidad y el equilibrio del Karma bajo presión emocional.
* **Equipamiento y Movilidad:**
  * **Sin Armadura o Armadura Ligera (Tela/Cuero):** Permiten aprovechar al máximo los 20 metros de desplazamiento gratuito por turno y la *Defensa Ágil*.
  * **Bastón o Combate Desarmado:** El *Bastón* ($1\text{d}6$ contundente, 2 manos) y los *Puños/Patadas* ($1\text{d}4$ contundente, doble empuñadura) son las armas naturales del canalizador de Chi, ideales tanto para combate letal como para incapacitar mediante *Puntos Vitales*.