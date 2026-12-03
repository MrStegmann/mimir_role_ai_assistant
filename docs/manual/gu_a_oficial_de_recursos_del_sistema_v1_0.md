# 🔋 Guía Oficial de Recursos del Sistema (Versión 1.0)
*Manual del Sistema "Gran Libro de las Cosas" — Gestión Vital, Reservas Mágicas, Desgaste y Recuperación*

Esta guía consolida, estandariza y equilibra los recursos fundamentales que impulsan a los aventureros en Azeroth. Este documento unifica los valores base según la categoría de creación de ficha (**Novato** vs. **Normal**), aclara los vacíos mecánicos de regeneración, define los riesgos de agotamiento extremo y conecta cada recurso con el ecosistema de combate, descansos y estados alterados.

---

## 📊 1. Tabla Resumen de Recursos del Sistema

| Recurso | Atributo de Escalado | Reserva Base (*Novato* / *Normal*) | Regeneración Pasiva en Combate | Al llegar a 0 | Ramas / Usuarios |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Puntos de Vida (PV)** | Constitución ($\text{CON}$) | **$15$ / $20$** ($+1$ por $\text{CON}$) | Ninguna (requiere sanación o descanso) | Estado de **Pre-Muerte** | Todos los personajes y criaturas |
| **Puntos de Maná** | Inteligencia ($\text{INT}$) | **$5$ / $10$** ($+1$ por $\text{INT}$) | **$1\text{D}4 + \text{Reg. Maná}$** *(si no lanza hechizos en el turno)* | **Fatiga Mágica** (permite gastar PV) | Arcano, Vil, Naturaleza, Nigromancia |
| **Cordura** | Ninguno *(Reserva fija)* | **$100$** *(Fijo)* | Ninguna (solo mediante descansos) | **Muerte Mental** (locura irreversible) | Sombras y Vacío *(sustituye al Maná)* |
| **Espíritu** | Voluntad ($\text{VOL}$) | **$5$ / $10$** ($+1$ por $\text{VOL}$) | Ninguna *(requiere meditación/oración)* | Bloqueo total de hechizos *(no usa PV)* | Fe (Luz / Elune), Elemental, Chi |

---

## ❤️ 2. Puntos de Vida (PV) y Supervivencia

Los **Puntos de Vida** representan la integridad física, la resistencia vital y la capacidad de un personaje para mantenerse consciente y operativo frente al daño.

### Cálculo y Escalado
* **Vida Base:** Todo personaje comienza con **$15\text{ PV}$** en categoría **Novato** o **$20\text{ PV}$** en categoría **Normal** *(la escala estándar de campaña)*.
* **Modificadores:** Cada punto en el atributo **Constitución ($\text{CON}$)** suma **$+1\text{ PV}$** a la reserva máxima. También puede incrementarse al subir de nivel, mediante rasgos positivos, encantamientos mágicos o armaduras especiales.

### Estado de Pre-Muerte ($0\text{ PV}$)
Cuando los Puntos de Vida de un personaje se reducen a **$0$**, no muere de forma instantánea, sino que entra en el estado alterado de **Pre-Muerte** (ver *Guía Oficial de Estados Alterados v1.0*):
1. **Incapacitación Total:** El personaje cae inconsciente, pierde automáticamente todo su **Maná** restante *(aunque conserva su **Espíritu** y su **Cordura** actual)* y no puede realizar acciones, reacciones ni moverse.
2. **Ventana de Salvación:** Puede ser estabilizado y rescatado de la muerte mediante sanación mágica, pociones de vida o una intervención exitosa de **Medicina** ($1\text{D}20 + \text{Sabiduría} + \text{Medicina}$).
3. **Muerte Definitiva y Alzamiento:** Si un personaje en *Pre-Muerte* no es estabilizado antes de que finalice la sesión actual (o sufre un remate letal declarado), pasa a estar **Muerto**. Un cadáver puede ser alzado como **No-Muerto (Zombi)** por un nigromante, quedando bajo el control absoluto de su amo.

### ⚖️ Balance v1.0: Puntos de Vida Temporales y Sobrecuración
* **Sin exceso de vida máxima:** Ninguna curación ordinaria puede elevar los PV por encima de su máximo natural.
* **Puntos de Vida Temporales (Escudos):** Ciertos efectos (como *Forma Úrsida*, *Milagro Radiante* o escudos arcanos/sagrados) otorgan **PV Temporales**. Estos absorben el daño antes que los PV reales, **no son acumulables** entre distintas fuentes (prevalece el valor mayor) y se desvanecen al finalizar el combate o tras un descanso.

---

## 💧 3. Puntos de Maná

El **Maná** es la energía mágica canalizada por los lanzadores cuya disciplina se basa en el intelecto, el estudio o la manipulación directa de las fuerzas cósmicas: **Arcano, Vil, Naturaleza y Nigromancia**. *(Nota: Los usuarios de Sombras sustituyen este recurso por la Cordura).*

### Cálculo y Regeneración
* **Maná Máximo:** Base de **$5\text{ puntos}$** (*Novato*) o **$10\text{ puntos}$** (*Normal*), sumando **$+1\text{ punto}$** por cada punto en **Inteligencia ($\text{INT}$)**.
* **Regeneración Pasiva en Turno:** Al finalizar tu turno, **si no has lanzado ningún hechizo** durante ese asalto *(incluida la fase defensiva previa o reacciones mágicas)*, recuperas automáticamente **$1\text{D}4 + \text{Regeneración de Maná}$** *(talento de Voluntad)*.
* **Pérdida por Pre-Muerte:** Al caer a $0\text{ PV}$, toda la reserva de maná restante se disipa al instante.

### Fatiga Mágica ($0\text{ de Maná}$)
Cuando un lanzador agota su reserva de maná, puede forzar su propio cuerpo para seguir conjurando a costa de su vitalidad:
* **Conversión Vital:** Puedes lanzar hechizos pagando **$1\text{ Punto de Vida}$** por cada **$1\text{ punto de Maná}$** que te falte para cubrir el coste del conjuro.
* **Riesgo Letal:** Este daño es interno y directo (ignora armaduras y mitigaciones). Si la *Fatiga Mágica* reduce tus PV a $0$, el hechizo se completa, pero caes inmediatamente en **Pre-Muerte**.

### ⚖️ Balance v1.0: Trucos y Recuperación Pasiva
* **Los Trucos no bloquean la regeneración:** El lanzamiento de hechizos de categoría **Truco** ($0\text{ de Maná}$) refleja canalizaciones menores y rutinarias; por tanto, **no impiden** activar la regeneración pasiva de $1\text{D}4 + \text{Reg. Maná}$ al final del turno, siempre que no se haya gastado ni 1 punto de Maná en conjuros durante ese asalto.
* **Escala de Recuperación en Descansos:** Un **Descanso Corto** restaura el **$50\%$** del Maná máximo (redondeado hacia abajo) + $1\text{D}4$; un **Descanso Largo** restaura el **$100\%$** de la reserva.

---

## 👁️ 4. Subcategoría de Maná: Cordura (Sombras y Vacío)

La **Cordura** es el recurso único utilizado exclusivamente por los usuarios de las **Sombras y el Vacío** en sustitución completa de los Puntos de Maná. Mide la estabilidad mental del lanzador frente a los susurros interminables de los Dioses Antiguos y la entropía cósmica.

### Reglas Fundamentales de la Cordura
* **Reserva Máxima Fija:** La Cordura tiene un máximo invariable de **$100\text{ puntos}$** (no escala con Inteligencia ni con Voluntad).
* **Consumo por Hechizos y Pifias:** Lanzar un hechizo de Sombras reduce la Cordura en una cantidad igual a su **coste de recurso**. Si obtienes una **Pifia Natural ($1$)** al conjurar, la mente sufre un latigazo psíquico y pierdes el **doble del coste** del hechizo.
* **Muerte Mental ($0\text{ de Cordura}$):** A diferencia del Maná, **no existe la Fatiga Mágica** para las Sombras. Si la Cordura llega a **$0$**, el personaje sucumbe a la locura absoluta, pierde el control permanente de su mente y pasa a considerarse **"muerto" mentalmente** *(convirtiéndose en un PNJ hostil o catatónico a discreción del Máster)*.

### Acción Adicional: Abrazar las Sombras
Como **Acción Adicional**, el usuario sombrío puede abrir su mente al Vacío para potenciar su ofensiva a costa de su cordura:
1. Lanza **$1\text{D}10$** para determinar cuánto poder te presta el Vacío.
2. El bono de daño obtenido se aplica a tu **siguiente ataque o hechizo ofensivo** dentro de un margen máximo de **$5\text{ turnos}$** (en combate) o **$5\text{ hechizos}$** (fuera de combate), tras lo cual se consume.
3. Debes superar inmediatamente una tirada de salvación de **$1\text{D}20 + \text{Voluntad} + \text{Res. Pérdida de Control}$** contra la Dificultad (DT) indicada. **Si fallas, pierdes el doble de la Cordura base.**

| Resultado ($1\text{D}10$) | Bono de Poder (Daño) | Pérdida Base de Cordura | DT Salvación de Voluntad | Pérdida si Falla Salvación |
| :---: | :---: | :---: | :---: | :---: |
| **1 – 2** | **$+1$** | $-2$ Cordura | **DT 10** | $-4$ Cordura |
| **3 – 4** | **$+2$** | $-4$ Cordura | **DT 12** | $-8$ Cordura |
| **5 – 6** | **$+3$** | $-6$ Cordura | **DT 14** | $-12$ Cordura |
| **7 – 8** | **$+4$** | $-8$ Cordura | **DT 16** | $-16$ Cordura |
| **9 – 10** | **$+5$** | $-10$ Cordura | **DT 18** | $-20$ Cordura |

### Recuperación de Cordura
La Cordura **no se regenera pasivamente** entre turnos ni con pociones de maná convencionales. Solo puede recuperarse mediante descanso profundo o intervenciones extraordinarias aprobadas por el Máster:
* **Escalado Progresivo por Turno:** Cada turno consecutivo dedicado exclusivamente a descansar en calma añade **$1\text{D}4$** acumulativo (empezando desde $0$ hasta un máximo de **$10\text{D}4$**).
* **Descanso Corto:** Permite lanzar **$5\text{D}4$** para recuperar Cordura.
* **Descanso Largo:** Permite lanzar **$10\text{D}4$** para recuperar Cordura.
* **La Tentación del Vacío (Regla de los $1$):** Dado que el Vacío nunca suelta fácilmente su presa, **todos los dados cuyo resultado natural sea $1$ quedan anulados y no recuperan Cordura**.

### ⚖️ Balance v1.0: Límites de Abrazar las Sombras y Descansos
* **Sin apilamiento y umbral de seguridad:** No puedes activar *Abrazar las Sombras* si ya tienes una carga activa pendiente de consumir, ni si el coste base de la tirada pudiera reducir tu Cordura por debajo de $1$.
* **Límite de Descansos Cortos:** Un usuario de Sombras solo puede beneficiarse de un máximo de **1 Descanso Corto** entre cada Descanso Largo, evitando bucles de recuperación infinita fuera de combate.

---

## ✨ 5. Espíritu

El **Espíritu** es la reserva sagrada, elemental y marcial empleada por los personajes que canalizan fuerzas basadas en la **Voluntad**: **Fe** *(Luz Sagrada y Elune)*, **Conexión Elemental** *(Chamanismo)* y **Chi** *(Artes Monásticas)*.

### Cálculo y Naturaleza del Recurso
* **Espíritu Máximo:** Base de **$5\text{ puntos}$** (*Novato*) o **$10\text{ puntos}$** (*Normal*), sumando **$+1\text{ punto}$** por cada punto en **Voluntad ($\text{VOL}$)**.
* **Persistencia en Pre-Muerte:** A diferencia del Maná, al entrar en estado de *Pre-Muerte* ($0\text{ PV}$), el personaje **NO pierde su Espíritu**; su conexión espiritual permanece intacta mientras siga con vida.
* **Agotamiento Estricto ($0\text{ de Espíritu}$):** El Espíritu **no permite** lanzar hechizos a costa de Puntos de Vida. Una vez agotado el Espíritu, el personaje queda completamente incapacitado para usar habilidades o hechizos que requieran este recurso *(salvo Trucos de coste $0$)* hasta que logre recuperarlo.

### Recuperación de Espíritu (Meditación, Oración y Armonización)
El Espíritu **nunca se regenera pasivamente con el paso de los turnos**. Para restaurarlo, el personaje debe detenerse y sintonizar con su fuente de poder mediante oraciones, meditación profunda o comunión elemental:
1. **Tirada de Canalización:** Realiza una prueba de **$1\text{D}20 + \text{Voluntad} + \text{Talento de Rama}$** *(Fe, Conexión Elemental o Chi)* contra la **Dificultad (DT)** establecida por el Máster según la calma o hostilidad del entorno.
2. **Cantidad Recuperada:** Si superas la DT, tiras **$1\text{D}4 + \text{Talento de Rama}$** *(en el caso de los usuarios de Chi, pueden optar por una tirada igual a su puntuación en Chi o $1\text{D}4$ como mínimo)*. El resultado se suma directamente a tu Espíritu actual.

### ⚖️ Balance v1.0: Economía de Recuperación en Combate y Descansos
Para que los lanzadores de Espíritu sean viables en encuentros prolongados sin eclipsar a los usuarios de Maná:
* **Coste de Acciones en Combate:** Realizar una oración, plegaria o meditación rápida en medio de un combate consume **2 Acciones** *(un turno completo sin atacar ni desplazarse)* y tiene una **DT base de $14$** *(ajustada por el ruido, el caos del combate o la resonancia elemental del entorno)*.
* **Recuperación en Descansos:** Fuera de combate, un **Descanso Corto** otorga una tirada de canalización con **Ventaja** (DT $10$) y restaura al menos el **$50\%$** del Espíritu máximo; un **Descanso Largo** restaura automáticamente el **$100\%$** del Espíritu.
* **Transferencia Prohibida:** A diferencia de las *Gemas de Maná* o la transferencia arcana, el Espíritu es íntimo e intransferible: ningún personaje puede ceder puntos de su propio Espíritu a otro aliado.

---

## 🔄 6. Tabla Comparativa de Descansos y Recuperación de Recursos

Para estandarizar el ritmo de aventura entre el Máster y los jugadores, la siguiente tabla resume cómo afecta cada tipo de descanso a todos los recursos del sistema:

| Tipo de Descanso | Duración Narrativa | Puntos de Vida (PV) | Puntos de Maná | Cordura *(Sombras)* | Espíritu *(Fe / Elemental / Chi)* |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Descanso Corto** *(Máx. 2 entre largos; 1 para usuarios de Sombras)* | $30 - 60\text{ minutos}$ de pausa segura | Recupera **$1\text{D}6 + \text{CON}$** *(requiere vendar/tratar heridas)* | Recupera **$50\%$** del máximo + $1\text{D}4$ | Lanza **$5\text{D}4$** *(resultados de $1$ no suman)* | Prueba con **Ventaja** (DT $10$) o mínimo **$50\%$** |
| **Descanso Largo** *(1 cada 24 horas)* | $6 - 8\text{ horas}$ de sueño y refugio | Recupera el **$100\%$** de PV *(si está estabilizado y sin hemorragias)* | Recupera el **$100\%$** de Maná | Lanza **$10\text{D}4$** *(resultados de $1$ no suman)* | Recupera el **$100\%$** de Espíritu |

---

## 📋 Resumen de Cambios y Balances Aplicados (v1.0)
1. **Alineación con Creación de Ficha (*Novato* vs. *Normal*):** Se incorporaron las reservas base de ambas categorías ($15/20\text{ PV}$ y $5/10$ para Maná y Espíritu) para mantener coherencia total entre los recursos del sistema y la creación de ficha.
2. **Clarificación de Trucos y Regeneración de Maná:** Se especificó que los *Trucos* (coste $0$) no bloquean la regeneración pasiva de $1\text{D}4 + \text{Reg. Maná}$ al final del turno, y se estandarizaron los **Puntos de Vida Temporales** (no acumulables).
3. **Economía de Acciones para el Espíritu:** Se definió exactamente cuántas acciones cuesta meditar u orar en combate ($2\text{ acciones}$, DT $14$) y cómo escala la recuperación en descansos cortos y largos.
4. **Cierre de Vacíos en Cordura:** Se integró la regla de no acumulación de *Abrazar las Sombras*, el límite de $1$ descanso corto entre descansos largos para usuarios de Sombras y la tabla completa de resultados y salvaciones.