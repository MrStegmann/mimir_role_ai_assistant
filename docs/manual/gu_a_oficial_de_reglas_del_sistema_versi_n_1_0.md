# 📜 Guía Oficial de Reglas del Sistema (Versión 1.0)

**Manual Base de Resolución, Entorno, Condiciones Especiales y Balance de Mesa**

Esta guía consolida, estandariza y equilibra las reglas transversales de `Reglas.md` dentro del ecosistema del **Gran Libro de las Cosas**. Actúa como el puente mecánico entre la creación de ficha, el combate táctico en entornos 3D, los estados alterados y la interacción con el mundo de Azeroth, evitando duplicidades con las guías especializadas.

## 1. Filosofía de Resolución y Tiradas Base

1. **La Regla de Oro (Narrativa antes que Dado):** Antes de lanzar cualquier dado, el jugador debe declarar y describir mediante rol (*emote*) **qué hace su personaje y cómo lo hace**, esperando la validación del Máster antes de tirar.

2. **Estructura Estándar de Prueba:** Toda acción con riesgo de fallo se resuelve mediante $1\text{D}20 + \text{Atributo} + \text{Talento}$ frente a una Dificultad (DT) fijada por el Máster o una tirada enfrentada.

3. **Ventaja y Desventaja:**

   * **Ventaja:** Lanzas $2\text{D}20$ y conservas el resultado **más alto**.

   * **Desventaja:** Lanzas $2\text{D}20$ y conservas el resultado **más bajo**.

   * **Cancelación:** Si un personaje posee simultáneamente Ventaja y Desventaja (sin importar cuántas fuentes otorguen cada una), ambas se anulan y realiza una única tirada normal de $1\text{D}20$.

## 2. Críticos, Pifias y Resoluciones Extremas

Solo los resultados **naturales** en el dado de veinte caras ($20$ puro o $1$ puro, antes de sumar atributos, talentos o bonificadores) activan resoluciones extremas (salvo rasgos específicos como *Abusón/a* que amplían el rango de crítico).

| Tirada Atacante / Activo | Tirada Defensor / Pasivo | Resolución Mecánica | 
| ----- | ----- | ----- | 
| **Crítico Natural (**$20$**)** | **Normal** | Impacto crítico garantizado. Se aplica el daño crítico del arma o conjuro (y activa rasgos como *Suertudo* una vez por objetivo). | 
| **Normal** | **Crítico Natural (**$20$**)** | **La defensa gana** y el defensor ejecuta inmediatamente un **Contraataque** gratuito sin consumir acciones. | 
| **Crítico Natural (**$20$**)** | **Crítico Natural (**$20$**)** | **La defensa siempre gana.** El golpe es detenido magistralmente, pero no se dispara contraataque gratuito. | 
| **Crítico Natural (**$20$**)** | **Pifia Natural (**$1$**)** | **Supercrítico:** El atacante inflige automáticamente el **daño máximo posible** de todos sus dados y causa directamente una **Herida Grave**. | 
| **Pifia Natural (**$1$**)** | **Crítico Natural (**$20$**)** | **Supercontraataque:** El defensor esquiva o bloquea la abertura y ejecuta un contraataque inmediato con un bonificador de $+5$ **al impacto**. | 
| **Pifia Natural (**$1$**)** | **Pifia Natural (**$1$**)** | **Gana la Defensa:** Aunque ambos fallan aparatosamente, el ataque no logra conectar. | 

### ⚖️ Balance v1.0: Límites en Tiradas Sin Oposición y Contraataques

* **En pruebas fuera de combate:** Un **Crítico Natural (**$20$**)** garantiza el mejor resultado posible dentro de los límites físicos razonables del personaje (no permite saltar $100\text{ metros}$ ni persuadir a un rey de regalar su corona sin contexto). Una **Pifia Natural (**$1$**)** implica un fallo con complicación narrativa o desgaste de equipo.

* **Sin cascada de contraataques:** Un *Contraataque* o *Supercontraataque* no puede encadenar otro contraataque adicional si el atacante original logra defenderse con éxito.

## 3. Percepción, Alcances y Escala Espacial (Entorno 3D)

Dado que el sistema abstrae distancias tridimensionales para mantener la fluidez táctica (conectado con el *Rango Efectivo de Acción* de $<10\text{ metros}$ de la *Guía Oficial de Combate v1.0*), se fijan los siguientes estándares de referencia:

### A. Distancia de Percepción Base

* **Referencia General (**$200\text{ metros}$**):** Es el límite estándar para detectar actividad, siluetas o sonidos notorios mediante $1\text{D}20 + \text{Sabiduría} + \text{Percepción}$ (como Acción Adicional en combate).

* **Modificadores Ambientales:** El Máster ajusta esta distancia según obstáculos sólidos, clima denso, altura o visibilidad reducida (que aplica $-5$ **a Percepción visual**, $-5$ **a Ataque** y $-5$ **a Defensa** salvo que se mitigue con *Visión nocturna*).

* **Percepción Mágica:** Usa $1\text{D}20 + \text{Inteligencia} + \text{Percepción Mágica}$ para detectar auras, trampas arcanas o escuelas activas.

### B. Tabla de Alcances Máximos de Referencia

Para evitar acciones inverosímiles en el campo de batalla, el Máster emplea estos techos de alcance (recordando que en combate existe un margen de gracia de $+10\text{m}$ como *Rango Efectivo* antes de exigir acción de movimiento):

| Categoría de Arma / Efecto | Alcance Efectivo Máximo | Nota Táctica | 
| ----- | ----- | ----- | 
| **Escopetas / Armas de dispersión** | $10\text{ metros}$ | Daño contundente cercano; pierde efectividad más allá de este umbral. | 
| **Hechizos estándar, pistolas y arcos cortos** | $30\text{ metros}$ | Distancia estándar de enfrentamiento medio. | 
| **Arcos largos** | $40\text{ metros}$ | Requiere línea de visión despejada. | 
| **Rifles de precisión** | $50\text{ metros}$ | Alcance óptimo para tiradores apostados y talento *Centinela*. | 

*(Nota: Las reglas detalladas de munición, armas arrojadizas e intercambio de objetos ligeros/pesados se rigen por la Guía de Armas y Munición y la Guía de Combate v1.0).*

## 4. Emboscadas y Ataques por Sorpresa

Cuando un personaje o grupo logra ocultarse con éxito (**Sigilo** frente a **Percepción**) e inicia una hostilidad sin haber sido detectado:

1. **Ronda de Sorpresa:** Los emboscadores actúan primero antes de lanzar la iniciativa estándar ($1\text{D}100$) y obtienen **Ventaja (**$2\text{D}20$**)** en su primer ataque.

2. **Golpe Letal / Desprevenido (Tirada de Sigilo):**

   * **Resultado** $\le 10$**:** El objetivo percibe el movimiento en el último instante; el ataque se resuelve como una tirada normal (con ventaja por sorpresa).

   * **Resultado** $> 10$ **(con armas finas o a distancia):** Se inflige automáticamente el **daño crítico** del arma.

   * **Crítico Natural (**$20$**) en Sigilo (con armas finas):** El atacante ejecuta un golpe letal. El objetivo debe superar una tirada de salvación de **Constitución + Resiliencia (DT 15)** o caer directamente en estado de **Pre-muerte** ($0\text{ PV}$).

### ⚖️ Balance v1.0: Protección contra Eliminación Instantánea de Jefes

* Si el objetivo de un Crítico Natural de emboscada pertenece a la categoría **Jefe** (o **Élite** de nivel superior), no muere ni cae en *Pre-muerte* de forma instantánea. En su lugar, recibe un **Supercrítico** (daño máximo de dados + *Herida Grave*) y queda **Aturdido** durante 1 turno.

## 5. Doble Empuñadura

Luchar empuñando un arma en cada mano permite realizar un ataque adicional con el arma secundaria (gastando su acción correspondiente), pero exige coordinación física. El rasgo *Manco* impide el uso de doble empuñadura.

| Estilo / Combinación de Armas | Penalizador Mano Dominante | Penalizador Mano Secundaria | Requisitos y Notas | 
| ----- | ----- | ----- | ----- | 
| **Combate Ágil** *(2 armas ligeras / finas)* | $-1$ | $-3$ | Mitigable con el rasgo *Ambidiestro/a ágil*. | 
| **Combate Mixto** *(1 arma estándar + 1 ligera)* | $-2$ | $-4$ | Requiere al menos $1\text{ punto}$ en *Brutalidad*. | 
| **Combate Robusto** *(2 armas estándar de 1 mano)* | $-3$ | $-5$ | Mitigable con el rasgo *Ambidiestro/a robusto*. | 
| **Empuñadura Titánica** *(Armas de 2 manos en 1 mano)* | $-5$ | $-7$ | Exige $3+$ **en Brutalidad** y rasgo *Ambidiestro/a robusto* (Nv. 2+). | 

## 6. Ataques de Oportunidad

Un personaje amenaza el espacio cuerpo a cuerpo inmediato a su alrededor. Se dispara un **Ataque de Oportunidad** gratuito (sin coste de acciones para el atacante, aunque limitado a **1 por ronda** por personaje) cuando un enemigo adyacente realiza cualquiera de las siguientes acciones:

1. **Abandonar el alcance cuerpo a cuerpo** o darle la espalda al combatiente sin haber utilizado previamente la acción física de **Empujar** o **Derribar** para abrir espacio (o sin usar una habilidad de retirada acrobática).

2. **Lanzar un conjuro** de categoría *Básico*, *Potente* o *Cataclismo* mientras está trabado en combate cuerpo a cuerpo (salvo aptitudes heroicas específicas como *Canciones de guerra*).

3. **Recargar un arma a distancia** o beber una poción estando en contacto directo con un enemigo armado.

## 7. Terreno Adverso y Riesgos Ambientales

El entorno de Azeroth influye activamente en la movilidad, las tiradas y la supervivencia:

* **Terreno Difícil** *(barro profundo, nieve espesa, escombros, agua hasta la cintura)*: Reduce el movimiento base a la **mitad** y aplica $-2$ **a las tiradas de Acrobacias y Defensa Ágil**.

* **Superficies Inestables / Resbaladizas** *(hielo, aceite, cubiertas de barco en tormenta)*: Moverse más de $10\text{m}$ o realizar maniobras bruscas exige superar **Destreza + Acrobacias (DT 12)** o caer en estado **Derribado**.

* **Suelo Putrefacto** *(conectado con la Guía Oficial para Usuarios de Nigromancia v1.0)*: Toda criatura viva que permanezca sobre esta área sufre pérdida progresiva de vitalidad ($1\text{ PV}$ por turno) y, a partir del **3.º turno consecutivo**, recibe $-1$ **acumulativo** a sus atributos y talentos hasta abandonar la zona. Cualquier hechizo de **Fuego** o **Luz Sagrada** de categoría *Rápido* o superior purifica el área al instante.

* **Clima Extremo** *(ventiscas de Rasganorte, calor abrasador de Tierras Inhóspitas)*: Exige tiradas periódicas de **Constitución + Resiliencia** (o uso de equipo/alquimia de protección) para evitar ganar acumulaciones de **Fatiga**.

## 8. Fatiga y Descansos

Para mantener la coherencia con la *Guía Oficial de Estados Alterados v1.0* y los sistemas de recuperación de recursos (*Guía Oficial de Recursos del Sistema v1.0*, *Guía de Sombras v1.0* y *Guía de Luz Sagrada v2.0*):

### A. Escala de Fatiga (Agotamiento)

La **Fatiga** se acumula por falta de sueño, marchas forzadas, clima extremo, *Fatiga Mágica* o efectos enemigos (salvación base: **Constitución + Resiliencia**):

| Acumulaciones | Efecto Mecánico Acumulativo | 
| ----- | ----- | 
| **1** | $-1$ a todas las tiradas físicas y de percepción. | 
| **2** | Velocidad de movimiento reducida a la **mitad**. | 
| **3** | $-2$ a todas las tiradas de ataque, defensa y salvación. | 
| **4** | Puntos de Vida máximos reducidos a la **mitad**. | 
| **5** | Velocidad reducida a $0\text{ metros}$ (incapacidad de desplazarse por sí mismo). | 
| **6** | **Colapso:** El personaje cae en estado de **Pre-muerte** (o muerte por agotamiento extremo si no es asistido). | 

### B. Estándares de Descanso

* **Descanso Corto (aprox. 30–60 minutos de tregua segura):** Permite vendar heridas leves, consumir raciones, recuperar recursos de clase según su guía (ej. $5\text{d}4$ de Cordura descartando los $1$s en Sombras, o meditar/rezar para Espíritu) y reducir **1 nivel de Fatiga** si se dispone de agua y alimento. Limitado a un máximo de **1 Descanso Corto** entre Descansos Largos.

* **Descanso Largo (mínimo 6–8 horas de sueño en lugar seguro):** Restaura los **Puntos de Vida** y el **Maná** al máximo, reduce hasta **2 niveles de Fatiga** (siempre que no se sufra el rasgo *Pesadillas* sin superar su salvación) y permite recuperar Cordura ($10\text{d}4$ descartando $1$s) o armonizar Espíritu plenamente.

## 9. Diferencias de Tamaño, Fuerza y Vulnerabilidades

### A. Diferencias de Tamaño y Fuerza

En Azeroth coexisten linajes con disparidades colosales de masa muscular y envergadura (desde un **Gnomo** o **Goblin** hasta un **Tauren**, **Vrykul** o **Huargen en forma de lobo**). Cuando se enfrentan razas de distinta escala física o dotadas del rasgo racial **Superfuerza** (*Orco, Tauren, Vrykul, Huargen Lobo*), las leyes de la física prevalecen sobre la técnica pura:

* **Maniobras Físicas (*Agarrar, Empujar, Derribar*):** Por cada categoría de tamaño superior a la del oponente (Pequeño $\rightarrow$ Mediano $\rightarrow$ Grande $\rightarrow$ Enorme), la criatura mayor obtiene **Ventaja (**$2\text{D}20$**)** en sus tiradas enfrentadas de **Brutalidad** y aplica **Desventaja** al oponente más pequeño. Nadie sin *Superfuerza* puede agarrar físicamente a un portador de *Superfuerza*, y es imposible agarrar o derribar a un objetivo dos o más categorías más grande sin herramientas o magia.

* **Choque de *Defensa Robusta* contra Masa Colosal:** Si un combatiente de escala significativamente menor intenta bloquear o parar con **Defensa Robusta** el embate directo de un gigante o portador de *Superfuerza*, **incluso una defensa exitosa o Crítica provocará que el defensor menor acabe Derribado** por la pura inercia del impacto (aunque evite el daño). Ante rivales colosales, los personajes pequeños deben priorizar **Defensa Ágil** (esquivar o desviar).

* **Impacto Pesado:** Las criaturas de tamaño *Grande* o superior (como Tauren, Vrykul u Ogros) añaden su modificador de **Brutalidad** completo al daño físico cuerpo a cuerpo (acumulable con el $+2$ de *Superfuerza*).

#### Tabla Comparativa de Enfrentamientos por Raza (Alianza, Horda y Otras)

| Raza 1 *(Atacante / Activo)* | Raza 2 *(Defensor / Oponente)* | Consecuencia de Tamaño y Fuerza | 
| ----- | ----- | ----- | 
| **Tauren / Vrykul** *(Grande · Superfuerza)* | **Gnomo / Goblin** *(Pequeño · Sin Superfuerza)* | **Disparidad Abismal (2 categorías):** Raza 1 tiene **Ventaja** en maniobras físicas y Raza 2 **Desventaja**. Si Raza 2 bloquea con *Defensa Robusta*, cae **Derribado** incluso con Crítico. Raza 2 **no puede agarrar ni derribar** a Raza 1 sin magia o artilugios. | 
| **Tauren / Vrykul** *(Grande · Superfuerza)* | **Humano / Kaldorei / Sin'dorei / No-muerto** *(Mediano · Sin Superfuerza)* | **Superioridad de Masa y Fuerza:** Raza 1 obtiene **Ventaja** en *Empujar, Agarrar y Derribar* (y Raza 2 **Desventaja**). Raza 2 no puede mantener agarrado a Raza 1 y sufre riesgo de **Derribo** al bloquear golpes pesados con *Defensa Robusta*. | 
| **Orco / Huargen (Forma Lobo)** *(Mediano/Robusto · Superfuerza)* | **Gnomo / Goblin** *(Pequeño · Sin Superfuerza)* | **Superioridad de Potencia Bruta:** Raza 1 obtiene **Ventaja** en maniobras de *Brutalidad* frente a Raza 2. Bloquear con *Defensa Robusta* siendo Raza 2 provoca caída automática en estado **Derribado** por inercia, aunque se mitigue el daño. | 
| **Orco / Huargen (Forma Lobo)** *(Mediano/Robusto · Superfuerza)* | **Humano / Troll / Draenei / Pandaren** *(Mediano · Sin Superfuerza)* | **Choque de Igual Escala con Superfuerza:** No hay penalización por altura, pero la *Superfuerza* de Raza 1 impide que Raza 2 lo agarre y hace que los impactos o bloqueos con *Defensa Robusta* puedan **Derribar** a Raza 2. | 
| **Enano / Pandaren / Draenei** *(Mediano · Complexión Densa)* | **Gnomo / Goblin** *(Pequeño · Ligero)* | **Diferencia de 1 Categoría:** Raza 1 gana **Ventaja** en tiradas enfrentadas de *Brutalidad* (*Agarrar, Empujar, Derribar*) y aplica **Desventaja** a Raza 2 debido al peso y centro de gravedad. | 
| **Tauren / Vrykul** *(Grande · Superfuerza)* | **Orco / Huargen (Forma Lobo)** *(Mediano · Superfuerza)* | **Duelo de Titanes:** Ambos poseen *Superfuerza* (pueden agarrarse y forcejear entre sí), pero Tauren/Vrykul conservan **Ventaja** en *Brutalidad* por su envergadura superior (*Grande* frente a *Mediano*). | 
| **Ogro / Gigante / Dragón** *(Enorme · Colosal)* | **Cualquier Raza Jugable** *(Pequeño o Mediano)* | **Fuerza Imparable:** Imposible detener sus golpes con *Defensa Robusta* sin salir **Derribado** o proyectado hacia atrás. Imposible agarrarlos físicamente sin magia o maquinaria de asedio; exige **Defensa Ágil** y flanqueo. | 

### B. Distinción entre Vulnerabilidades Elementales y Físicas

Para evitar solapamientos con la *Guía Oficial de Armaduras y Escudos (v1.0)*:

* **Vulnerabilidad / Resistencia Física de Armadura:** Depende exclusivamente del material de la pieza impactada (*Tela, Cuero, Malla, Placas*) frente al tipo de daño físico (*Cortante, Perforante, Contundente*) y se rige por las tablas de dicha guía.

* **Vulnerabilidad Elemental / Cósmica de Criatura:** Es una propiedad intrínseca del objetivo (ej. elementales de agua frente a *Aire/Relámpago*, o no-muertos frente a *Luz Sagrada* y *Fuego*).

  * **Vulnerable:** El objetivo recibe $\times 1.5$ **(o** $+1\text{d}4$ **adicional según rasgo)** de daño de ese elemento e ignora la *Resistencia Mágica* natural de la criatura.

  * **Resistente:** El daño de ese elemento se reduce a la **mitad** (redondeando hacia abajo).

  * **Inmune:** El objetivo recibe $0$ **de daño** y no sufre estados alterados derivados de esa fuente elemental.