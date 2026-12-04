# Sistema de Profesiones (Versión 1.0)

Las profesiones representan los oficios, artes y conocimientos técnicos que un personaje domina fuera del combate directo. Permiten recolectar recursos del entorno, fabricar equipo, preparar consumibles, reparar armaduras dañadas y obtener ingresos adicionales entre aventuras.

---

## 1. Aprendizaje y Límites de Profesión
* **Profesión de Trasfondo (Paso 7):** Al crear la ficha, cada personaje puede elegir **1 profesión inicial** en **Nivel 1 (Novato)** sin coste adicional.
* **Límite de Profesiones:** Un personaje puede conocer un máximo de **2 profesiones simultáneas** (1 de trasfondo + 1 aprendida posteriormente mediante rol, instructores o misiones). *Nota: Si un jugador desea aprender una tercera, deberá abandonar una de las anteriores, perdiendo su progreso.*
* **Atributo Base:** Todas las tiradas de profesión se resuelven mediante pruebas de **Sabiduría**:
  $$\text{Tirada de Profesión} = 1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión} + \text{Bonificadores}$$
  *(Nota: Talento o Rasgos aplicables como "Maestro rúnico" o el racial "Perfeccionamiento" de los Gnomos se suman aquí si corresponden).*

---

## 2. Progresión y Rangos de Maestría
Cada profesión cuenta con **6 rangos de maestría**. A medida que el personaje sube de nivel, desbloquea materiales más exóticos, mejora su **Dado de Calidad** y obtiene ventajas pasivas en su oficio.

### Cómo ganar Experiencia de Profesión (EXP-P)
La experiencia de profesión es independiente de la experiencia de nivel de combate y se obtiene realizando trabajos exitosos:
* **Fabricación o Recolección exitosa:** Otorga EXP-P según la rareza del material trabajado:
  * **Común:** +10 EXP-P
  * **Poco Común:** +25 EXP-P
  * **Raro:** +50 EXP-P
  * **Épico:** +100 EXP-P
  * **Legendario:** +200 EXP-P
* **Reparación o Desmantelamiento:** Otorga la mitad de la EXP-P correspondiente a la rareza del objeto (mínimo 5 EXP-P).
* **Misiones de Profesión:** Los hitos de rango (Nivel 3, 5 y 6) requieren superar una **Misión de Profesión** diseñada y arbitrada por el Máster (ej. *forjar un arma en una fragua elemental, encontrar una receta perdida o curar una plaga rara*).

### Tabla de Niveles de Profesión

| Nivel | Rango | Requisito de Ascenso | Materiales Desbloqueados | Dado de Calidad | Ventaja de Rango |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **1** | **Novato** | Trasfondo inicial (o instrucción básica) | Comunes | $1\text{d}4$ | Permite realizar reparaciones básicas y recolectar nodos comunes. |
| **2** | **Aprendiz** | $100\text{ EXP-P}$ | Comunes | $1\text{d}4 + \text{Nivel}$ | **Ahorro de recursos:** Al fallar un proceso, recuperas el $50\%$ de los materiales básicos. |
| **3** | **Artesano** | $250\text{ EXP-P} + \text{Misión}$ | Poco Comunes | $1\text{d}6 + \text{Nivel}$ | **Maestría Básica:** Obtienes **Ventaja** en todas las tiradas de profesión sobre materiales *Comunes*. |
| **4** | **Experto** | $500\text{ EXP-P}$ | Raros | $1\text{d}8 + \text{Nivel}$ | **Ojo Clínico:** Obtienes **Ventaja** en tiradas de *Inspección / Rastreo* de cualquier material y puedes aplicar *Recubrimientos* avanzados. |
| **5** | **Maestro** | $1000\text{ EXP-P} + \text{Misión}$ | Épicos | $1\text{d}10 + \text{Nivel}$ | **Manos Expertas:** Obtienes **Ventaja** sobre materiales *Poco Comunes* y puedes **ignorar 1 fallo simple** (no pifia) durante los 3 pasos de fabricación, tratándolo como $+0$. |
| **6** | **Gran Maestro** | $2000\text{ EXP-P} + \text{Misión Magnánima}$ | Legendarios | $1\text{d}12 + \text{Nivel}$ | **Obra Maestra:** Obtienes **Ventaja** sobre materiales *Raros*. Tus creaciones Legendarias pueden albergar propiedades únicas o efectos mágicos mayores. |

---

## 3. Rareza de Materiales y Dificultades (DT)
Un personaje **no puede** fabricar objetos ni extraer nodos de una rareza superior a la desbloqueada por su nivel de profesión. Sin embargo, sí puede intentar **Inspeccionar/Identificar** materiales de un rango inmediatamente superior al suyo con Desventaja.

| Rareza del Material | Nivel Requerido | DT Inspección / Rastreo | DT Recolección / Proceso | Ejemplos de Materiales |
| :--- | :---: | :---: | :---: | :--- |
| **Común** | Nivel 1 (Novato) | DT 10 | DT 10 | Hierro, Cobre, Tela de Lino, Cuero Ligero, Madera de Fresno, Flor de Paz. |
| **Poco Común** | Nivel 3 (Artesano) | DT 12 | DT 14 | Acero, Plata, Tela de Seda, Cuero Curtido, Madera de Roble Férreo, Raíz de Plata. |
| **Raro** | Nivel 4 (Experto) | DT 15 | DT 18 | Mitril, Veraplata, Tela de Seda Sutil, Cuero Grueso, Madera de Secuoya, Flor de Loto. |
| **Épico** | Nivel 5 (Maestro) | DT 18 | DT 22 | Adamantita, Torio, Paño Rúnico, Escamas de Dragón Menor, Madera Ancestral, Loto Negro. |
| **Legendario** | Nivel 6 (Gran Maestro) | DT 22 | DT 26 | Elementium, Hierro Negro Puro, Tela Etérea, Piel de Quimera, Madera del Árbol del Mundo, Sangre de Dios Antiguo. |

---

## 4. Mecánica de Recolección y Extracción
Para obtener materias primas en el mundo (vetas de mineral, plantas silvestres, pieles de bestias abatidas o maderas nobles), se siguen dos fases:

1. **Inspección / Rastreo (Opcional):** Tirada de $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT de Inspección**.
   * *Éxito:* Identificas la pureza del nodo, si está contaminado o trampas naturales, y obtienes **+2** a la tirada de extracción.
2. **Recolección / Desuello:** Tirada de $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT de Recolección**.
   * **Crítico Natural:** Extraes el doble de unidades ($2\times$) y obtienes 1 componente secundario raro (ej. una gema sin tallar o glándula de veneno).
   * **Éxito:** Extraes **1 unidad** lista para procesar.
   * **Fallo:** No logras extraer material útil y el nodo queda agotado o dañado.
   * **Pifia Natural:** Rompes tu herramienta de recolección (requiere reparación) y arruinas el nodo por completo.

---

## 5. El Proceso de Fabricación (3 Pasos)
Fabricar un objeto, arma, armadura o consumible requiere disponer de los **materiales**, una **estación de trabajo adecuada** (fragua, telar, mesa de alquimia, kit portátil...) y superar una secuencia de **3 pasos técnicos** específicos de cada profesión.

### Resolución de los 3 Pasos
En cada paso, el jugador describe su acción (siguiendo la *Regla de Oro* del rol) y realiza una tirada de **$1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$** contra la **DT de Proceso** del material:

* **Crítico Natural (20 en el dado):** Sumas **+2** al Dado de Calidad final.
* **Éxito ($\ge \text{DT}$):** Sumas **+1** al Dado de Calidad final.
* **Fallo ($< \text{DT}$):** Restas **-1** al Dado de Calidad final.
* **Pifia Natural (1 en el dado):** Restas **-2** al Dado de Calidad final. *(Si acumulas 2 pifias en el mismo proyecto, el trabajo fracasa catastróficamente y los materiales se pierden).*

### Tirada Final de Calidad
Una vez completados los 3 pasos, el jugador lanza el **Dado de Calidad** correspondiente a su nivel de profesión y suma los modificadores acumulados:
$$\text{Calidad Final} = \text{Dado de Calidad} + \text{Nivel (si es Nv. 2+)} + \text{Modificadores de los 3 Pasos}$$

---

## 6. Impacto de la Calidad en Juego y Comercio
El valor numérico de la **Calidad Final** determina el acabado de la pieza, su valor de venta frente a mercaderes (antes de aplicar tiradas de *Carisma + Comercio*) y sus bonificadores mecánicos:

| Calidad Final | Categoría de Acabado | Multiplicador de Precio | Efecto Mecánico en Equipo (Armas/Armaduras) | Efecto en Consumibles (Pociones/Comida/Runas) |
| :---: | :--- | :---: | :--- | :--- |
| **$\le 2$** | **Defectuoso** | $\times 0.5$ | El objeto es funcional pero frágil. Pierde durabilidad el doble de rápido o sufre $-1$ a su atributo base. | Efecto reducido a la mitad (o duración reducida en 1 turno). |
| **$3 - 5$** | **Estándar** | $\times 1.0$ | Estadísticas base normales según la tabla de equipo del sistema. | Efecto estándar del consumible. |
| **$6 - 8$** | **Superior** | $\times 1.5$ | **+1** al daño (armas) o **+1** a la mitigación/durabilidad extra (armaduras). | **+2** puntos adicionales de sanación/daño o **+1 turno** de duración. |
| **$9 - 12$** | **Obra Maestra** | $\times 2.5$ | **+2** al daño o mitigación. Permite añadir **1 ranura de recubrimiento** adicional sin penalización. | Potencia máxima: aumenta el dado de efecto en un tamaño (ej. $1\text{d}6 \rightarrow 1\text{d}8$). |
| **$13+$** | **Reliquia Artesanal** | $\times 4.0+$ | **+3** al daño o mitigación y otorga **1 propiedad pasiva menor** aprobada por el Máster (ej. *afilado*, *ligero*, *resistente a un elemento*). | Efecto doble o aplicación en área/persistente según el tipo de consumible. |

---

## 7. Reparación, Mantenimiento y Desmantelamiento

### Reparación de Equipo Dañado
Durante los combates, las armaduras y escudos pierden durabilidad o sufren estados de deterioro (como al recibir daño de tipo *Vulnerable*).
* **Requisitos:** Tener al menos **Nivel 1** en la profesión correspondiente al material (Herrería para metal, Peletería para cuero, Sastrería para tela, Carpintería para madera/arcos) y 1 unidad de material de reparación (retales, lingotes o placas).
* **Tirada:** Una única tirada de $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT del material** del objeto.
* **Resultado:** Si tiene éxito, restaura el estado y la durabilidad de la pieza. En caso de crítico, refuerza temporalmente la pieza otorgando $+1$ de mitigación hasta el siguiente golpe recibido.

### Desmantelamiento (Reciclaje)
Un artesano puede desmontar piezas de equipo enemigas o botín antiguo para recuperar materias primas:
* **Tirada:** $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT de Recolección** del material.
* **Éxito:** Recuperas entre $1$ y $2$ unidades del material base (y esencias mágicas si el objeto estaba encantado y eres Encantador).

---

## 8. Catálogo Oficial de Profesiones (v1.0)

| Profesión | Descripción y Rol en Partida | Paso 1 | Paso 2 | Paso 3 |
| :--- | :--- | :--- | :--- | :--- |
| **Herrería** | Forja de armas cuerpo a cuerpo, escudos, armaduras de malla/placas y recubrimientos metálicos. Reparación de metal. | Fundición | Forja | Templanza |
| **Sastrería** | Confección de túnicas, capas, armaduras de tela, bolsas de inventario y remiendos textiles. | Corte de patrones | Costura | Acabado |
| **Peletería** | Curtido de pieles, creación de armaduras de cuero, carcajes, refuerzos y remiendos de cuero. | Preparación de piel | Curtido | Elaboración |
| **Carpintería** | Talla de arcos, ballestas, bastones mágicos, lanzas, escudos de madera y flechas especiales. | Medición | Corte | Ensamblaje |
| **Minería** | Prospección, extracción de menas en vetas y fundición de lingotes puros para otros artesanos. | Localización | Extracción | Refinamiento |
| **Joyería** | Talla de gemas preciosas, engaste en ranuras de equipo y creación de anillos y amuletos. | Tallado | Engaste | Pulido |
| **Cocina** | Preparación de raciones y banquetes que previenen la **Fatiga** y otorgan bonificadores temporales tras descansar. | Preparación | Cocción | Emplatado |
| **Ingeniería** | Creación de artilugios mecánicos, explosivos, miras telescópicas, ganzúas maestras y munición especial. | Diseño | Ensamblaje | Pruebas |
| **Encantamiento** | Desencantar objetos mágicos e imbuir armas o armaduras con propiedades elementales o arcanas. | Preparación | Canalización | Sellado |
| **Inscripción** | Creación de pergaminos de hechizos (de un solo uso), grimorios, mapas y runas de mejora. *(Sinergia con Rasgo: Maestro rúnico)*. | Preparación | Escritura | Sellado |
| **Alquimia** | Destilación de pociones de vida/maná, elixires de resistencia climática (Frío/Calor) y venenos para armas. | Preparación | Mezcla | Destilación |
| **Herboristería** | Identificación, recolección y secado de flora silvestre y reactivos botánicos para alquimia y medicina. | Identificación | Recolección | Procesado |
| **Medicina** | Anatomía, cirugía de campo y tratamiento avanzado de **Heridas Leves, Moderadas y Graves** sin gastar magia. | Diagnóstico | Intervención | Curación |