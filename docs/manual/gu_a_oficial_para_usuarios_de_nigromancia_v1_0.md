# 💀 Guía Oficial para Usuarios de Nigromancia (Versión 1.0)
*Manual del Sistema "Gran Libro de las Cosas" — Rama de Magia de la Muerte, Plagas y No-Muerte*

---

## 1. Filosofía y Naturaleza de la Magia Nigromántica
En la cosmología de Azeroth, la **Nigromancia** es la manipulación directa de la energía de la **Muerte** y la **Entropía Biológica**. A diferencia de los druidas (que veneran el ciclo de la vida) o de los usuarios de las Sombras (que se rinden a los susurros del Vacío), el nigromante actúa como un **profanador y soberano de lo caduco**:
* **El Culto a la Decadencia:** El nigromante no extrae su fuerza de la luz interior ni de la armonía natural, sino de la **podredumbre, la enfermedad y la muerte** que lo rodea. Por ello, busca transformar el campo de batalla en un entorno hostil y moribundo para empoderarse.
* **Dominio de la Carne y el Alma:** El talento **Nigromántico** (Inteligencia) engloba el control sobre los cadáveres y espíritus no-muertos, las maldiciones de plaga, la putrefacción orgánica y la magia ancestral de muerte de los **Drust**.
* **Cosecha Vital:** La energía vital de plantas, bestias y humanoides es combustible puro para un nigromante; lo que para otros es veneno y descomposición, para él es sustento y poder.

---

## 2. Ecosistema de Recursos: Maná e Inteligencia
Los usuarios de Nigromancia utilizan el **Maná** como reserva canalizadora y escalan su poder mediante el atributo **Inteligencia (INT)** y el talento **Nigromántico**:
* **Reserva Máxima de Maná:** Base de **5 puntos** (categoría *Novato*) o **10 puntos** (categoría *Normal*), sumando **+1 al Maná máximo por cada punto de Inteligencia (INT)**.
* **Regeneración Pasiva Estándar:** Al final de tu turno, **si no has lanzado ningún hechizo** durante ese asalto, recuperas **$1\text{d}4 + \text{Regeneración de Maná}$** (talento de Voluntad). *(Nota: Esta restricción desaparece mientras permanezcas sobre **Suelo Putrefacto**).*
* **Fatiga Mágica ($0$ de Maná):** Si agotas tu reserva de maná, puedes seguir lanzando hechizos sacrificando tus propios **Puntos de Vida** ($1\text{ PV}$ por cada $1\text{ punto de Maná}$ faltante).
* **Pre-muerte ($0\text{ PV}$):** Al caer a $0\text{ PV}$, pierdes todo tu maná restante de forma inmediata y tus esbirros no-muertos menores quedan sin órdenes activas hasta que seas estabilizado.

---

## 3. Mecánica de Clase: Corrupción del Entorno y Suelo Putrefacto
El rasgo distintivo del nigromante es su capacidad para marchitar la vida circundante y convertir el terreno en un foco de muerte activa.

### A. Crear Suelo Putrefacto (*Profanar el Terreno*)
* **Coste y Activación:** Como **1 Acción Principal** y gastando **3 puntos de Maná**, el nigromante corrompe el suelo en un radio de **5 metros** alrededor de sí mismo (o centrado en un punto visible a un máximo de **$15\text{m}$**).
* **Duración:** El *Suelo Putrefacto* creado permanece activo durante **4 turnos** (o de forma permanente fuera de combate si el terreno posee abundante materia orgánica y el Máster lo permite).
* **Efecto en Otros Personajes (Regla Oficial de Terreno Adverso):**
  * Todo ser vivo (aliado o enemigo, excluyendo al propio nigromante y a los no-muertos) que pise o permanezca en el área está protegido durante sus **2 primeros turnos** dentro de la zona.
  * A partir del **inicio de su 3.º turno consecutivo** dentro del *Suelo Putrefacto*, sufre automáticamente **1 punto de daño directo** (ignora armadura) y pierde **1 punto en todos sus atributos y talentos** (hasta un mínimo de $0$) al final de cada turno que siga dentro. Abandonar la zona detiene la pérdida y restaura los atributos/talentos perdidos tras un descanso corto.

### B. Empoderamiento en la Podredumbre
Siempre que el nigromante se encuentre físicamente sobre **Suelo Putrefacto** (ya sea creado por él mismo o natural, como pantanos plagados, fosas comunes o tierras de la Plaga):
1. **Bonificación de Poder ($+2$):** Suma un bonificador fijo de **$+2$** a las tiradas de efecto (daño, maldiciones o sanación profana) de todos sus hechizos nigrománticos.
2. **Canalización Incesante:** Su **Regeneración de Maná pasiva** ($1\text{d}4 + \text{Reg. Maná}$) se activa al final de cada turno **incluso aunque haya lanzado hechizos** durante ese asalto.

### C. Cosecha de Vitalidad (Flora y Fauna)
Como **Acción Adicional** (1 vez por turno), el nigromante puede absorber la esencia vital de plantas, animales pequeños o criaturas moribundas en un radio de **10 metros**:
* **Sobre Flora / Entorno Vivo:** Marchita irreversiblemente la vegetación del área (convirtiéndola en tierra muerta) para recuperar **$1\text{d}4$ puntos de Maná** o **$1\text{d}4$ Puntos de Vida** (a elección).
* **Sobre Bestias Menores / Alimañas:** Mata instantáneamente a animales pequeños no hostiles (ratas, cuervos, insectos, ganado menor) en el radio para recuperar **$1\text{d}4 + 1$ PV o Maná**.
* **Sobre NPCs o Jugadores (Drenaje Hostil):** Contra criaturas conscientes o combatientes, el nigromante **no** puede drenarlos con esta Acción Adicional; debe utilizar sus hechizos específicos de sifón o enfermedad (que requieren tirada de ataque o salvación).

---

### ⚖️ Balance v1.0: Límites de la Podredumbre y Suelo Putrefacto
Para evitar que un nigromante inunde todo el mapa con zonas de degradación acumulativa o abuse de la regeneración infinita de maná sin riesgo táctico, se aplican las siguientes reglas vinculantes:

1. **No Acumulación de Zonas:** Si dos áreas de *Suelo Putrefacto* se solapan, sus efectos **no se suman**. Un personaje solo puede sufrir la pérdida de $1\text{ PV}$ y $-1$ a atributos/talentos una vez por turno, y el nigromante recibe como máximo $+2$ de poder total.
2. **Límite de Zonas Activas:** Un nigromante solo puede mantener **1 área de *Suelo Putrefacto*** creada activamente a la vez. Si crea una nueva, la anterior se disipa en cenizas inertes.
3. **Cooldown de Cosecha Vital:** Una zona de flora marchitada mediante *Cosecha de Vitalidad* queda estéril y **no puede volver a ser drenada** durante el resto de la escena. Además, el nigromante solo puede beneficiarse de *Cosecha de Vitalidad* **dos (2) veces por combate** (evitando curarse infinitamente en mitad de un bosque).
4. **Fuego Purificador:** Cualquier hechizo de **Fuego** o **Luz Sagrada** de categoría *Rápido* o superior lanzado directamente sobre un *Suelo Putrefacto* purifica y destruye el área corrupta de inmediato.

---

## 4. Mecánica de Clase: Alzar y Comandar No-Muertos
Alzar cadáveres es el pilar táctico de la nigromancia. Para mantener la fluidez de los turnos en mesa y respetar la *Guía Oficial de Recursos del Sistema v1.0* (donde un jugador muerto puede ser alzado como zombi bajo control del amo), se establecen las siguientes normas:

### A. Reglas de Alzamiento
* **Requisito de Cadáver:** Para alzar un esbirro no-muerto (esqueleto, zombi o necrófago) debe existir un cuerpo físico intacto (no calcinado ni desintegrado) a un máximo de **$15\text{ metros}$**.
* **Tipos de Siervos:**
  1. **Siervos Menores (Esqueletos / Zombis básicos):** Se alzan mediante hechizos nigrománticos estándar. Poseen estadísticas fijas determinadas por el conjuro o el Máster (típicamente $8-12\text{ PV}$, movimiento $15\text{m}$ y ataque cuerpo a cuerpo básico).
  2. **Jugadores o NPCs Caídos (Regla Oficial de *Guía Oficial de Recursos del Sistema v1.0*):** Si un personaje muere (tras no ser salvado en estado de *Pre-muerte*), el nigromante puede alzarlo como **Zombi**. Conserva su equipo físico básico (sin habilidades mágicas ni rasgos mentales), actúa bajo el **control absoluto del nigromante**, y su estado de putrefacción irreversible impide cualquier resurrección convencional posterior mientras siga alzado.

### ⚖️ Balance v1.0: Economía de Acciones y Límite de Esbirros
Para impedir que un solo jugador monopolice el tiempo de combate manejando 10 criaturas a la vez:
1. **Límite de Control Simultáneo:** Un nigromante puede mantener bajo su control activo un máximo de **1 esbirro no-muerto** (en categoría *Novato*) o **2 esbirros no-muertos** (en categoría *Normal*). Si alza uno adicional superando este límite, el esbirro más antiguo se desploma inerte. *(Nota: Ciertos hechizos de categoría Potente o Cataclismo pueden especificar excepciones temporales).*
2. **Mando Mental (Economía de Turno):** Los esbirros no-muertos actúan inmediatamente **después del turno del nigromante**. El nigromante puede dar órdenes verbales o mentales gratuitas una vez por turno (ej. *"ataca a ese objetivo"*, *"defiéndeme"*), sin gastar sus propias acciones ofensivas, pero los esbirros **no pueden realizar acciones complejas** (como usar pociones, abrir cerraduras o lanzar hechizos).
3. **Inmunidad al Terreno Putrefacto:** Los esbirros no-muertos son completamente inmunes a los efectos negativos del *Suelo Putrefacto* y, mientras pisen uno, ganan **$+1$ a sus tiradas de ataque**.

---

## 5. Fricción Cósmica y Vulnerabilidades de Clase
El vínculo del nigromante con la Muerte conlleva riesgos narrativos y mecánicos claros frente a otras fuerzas del universo:

* **Choque con la Luz Sagrada:**
  * Los esbirros no-muertos reciben **+$1\text{d}4$ de daño adicional** de cualquier hechizo ofensivo de **Luz Sagrada** (*Juicio Cósmico*).
  * El propio nigromante, si se encuentra empoderado sobre *Suelo Putrefacto*, sufre **$-1$ a sus tiradas de salvación** contra efectos de purificación o expulsión de la Luz Sagrada.
* **Hostilidad Social y Natural:**
  * Mantener esbirros alzados o generar *Suelo Putrefacto* en entornos civilizados provoca rechazo inmediato, pánico o persecución por parte de guardias, clérigos y druidas (quienes detectan la profanación de la tierra a gran distancia).
  * La sanación recibida por un nigromante mediante magia de **Naturaleza** se reduce a la **mitad** (redondeado hacia abajo) debido al rechazo entre la vida silvestre y la entropía de su cuerpo.

---

## 6. Construcción Recomendada del Usuario de Nigromancia
Para maximizar la supervivencia, el control del terreno y la sinergia con tus esbirros dentro del *Gran Libro de las Cosas*:

* **Atributos Prioritarios:**
  1. **Inteligencia (Talento: Nigromancia):** Tu atributo principal. Determina tu reserva máxima de Maná, el acierto mágico, la potencia de tus enfermedades y maldiciones, y la eficacia para controlar no-muertos o magia Drust.
  2. **Voluntad (Talentos: Regeneración de Maná y Res. Mágica):** Esencial para potenciar la regeneración continua de maná sobre *Suelo Putrefacto* y mitigar el daño mágico enemigo (especialmente de Luz o Fuego).
  3. **Constitución (Talentos: Fortaleza y Resiliencia):** Muy recomendable para resistir en media distancia junto a tus esbirros y disponer de un colchón seguro si recurres a la *Fatiga Mágica*.
* **Rasgos Positivos Recomendados:**
  * **Hechicero (Nigromancia):** Suma $+1$ por nivel al talento *Nigromancia* (a nivel 3 reduce en $1$ el coste de maná de todos tus hechizos nigrománticos, facilitando crear *Suelo Putrefacto* por solo $2\text{ Maná}$).
  * **Resiliente:** Suma $+1$ por nivel a *Resiliencia* (y a nivel 3 suma $+1$ a *Fortaleza*), reforzando la resistencia física propia de quienes manipulan plagas y enfermedades.
  * **Sensibilidad Mágica:** Suma $+1$ por nivel a *Percepción Mágica*, permitiéndote rastrear rastros de muerte, espíritus errantes o cadáveres ocultos bajo tierra.
* **Equipamiento y Posicionamiento:**
  * **Armadura de Tela o Cuero:** La **Tela** ($+4$ Red. Mágica) maximiza la protección contra lanzadores rivales sin penalizar el movimiento, mientras que el **Cuero** ($+2$ Red. Física, $+1$ Red. Mágica) ofrece mayor aguante si te mantienes en media distancia ($10\text{m} - 20\text{m}$) desplegando *Suelo Putrefacto* bajo tus pies y usando a tus esbirros como barrera frontal.