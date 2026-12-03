# 🛡️ Guía Oficial de Armaduras y Escudos (v1.0)

Las armaduras y los escudos constituyen la principal línea de defensa física y mágica de un aventurero. A diferencia de otros sistemas, aquí la protección es **localizada y dinámica**: cada pieza absorbe daño de manera independiente, se desgasta con el castigo del combate y exige una preparación física acorde a su peso.

---

## 1. Funcionamiento General de las Armaduras

### Protección Localizada
La armadura **no otorga una puntuación global** por llevar un conjunto completo; cada pieza funciona de forma totalmente independiente según la zona impactada:
* **Cabeza:** Protege la cabeza y el cuello. *(Ranura TRP: `Cabeza`)*
* **Pecho:** Protege todo el torso, incluyendo cintura, hombros y brazos. *(Ranura TRP: `Pecho`)*
* **Guantes:** Protege antebrazos y manos. *(Ranura TRP: `Manos`)*
* **Piernas:** Protege de cintura para abajo, incluyendo los pies. *(Ranura TRP: `Piernas`)*

> **Regla de Impacto:** Si un enemigo te golpea en el pecho, únicamente te beneficiarás de la mitigación y cualidades de la pieza equipada en el **Pecho**, y solo esa pieza sufrirá desgaste. Si no se especifica zona en un ataque general, el Máster determinará el impacto (habitualmente el *Pecho*).

### Durabilidad y Estado "ROTA"
* Cada pieza posee una reserva de **Durabilidad** (medida en impactos absorbidos).
* Cada golpe que impacte en esa zona y cuya mitigación entre en juego reduce la durabilidad en **1 punto** (o **2 puntos** si la armadura es *Vulnerable* al tipo de daño).
* **Armadura ROTA (Durabilidad 0):** Una pieza que llega a $0$ de durabilidad queda **ROTA**. Mientras esté rota, **no proporciona ninguna Reducción Física ni Mágica**, ni otorga ninguna de sus cualidades o encantamientos hasta ser reparada por un artesano.

### Atributos de Protección y Penalizadores
* **Reducción Física (`Red. Física`):** Resta puntos directos al daño físico entrante tras superar tu defensa. Puede reducir el daño hasta $0$.
* **Reducción Mágica (`Red. Mágica`):** Resta puntos directos al daño mágico entrante. Puede reducir el daño hasta $0$. *(Nota: Si una armadura mitiga daño, no se aplica el talento pasivo de Fortaleza ni Resistencia Mágica del personaje).*
* **Penalizadores (`Mov` y Talentos):** Las piezas pesadas reducen la distancia base de movimiento gratuito (en metros) y penalizan tiradas de agilidad, sigilo o precisión manual.

---

## 2. Tipos de Armadura y Afinidad al Daño Físico

Existen cuatro categorías base de armadura, cada una con un comportamiento distinto frente a los tres tipos de daño físico (**Perforante**, **Cortante** y **Contundente**):

| Tipo de Armadura | Red. Física | Red. Mágica | Durabilidad Base | vs. Perforante | vs. Cortante | vs. Contundente |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tela** | $0$ | $+4$ | $2\text{ golpes}$ | Vulnerable | Vulnerable | Vulnerable |
| **Cuero** | $+2$ | $+1$ | $4\text{ golpes}$ | Vulnerable | Débil | Normal |
| **Malla** | $+4$ | $0$ | $6\text{ golpes}$ | Vulnerable | Resistente | Débil |
| **Placas** | $+6$ | $0$ | $8\text{ golpes}$ | Resistente | Muy Resistente | Vulnerable |

### Tabla de Efectos por Tipo de Arma Física
*(Balance v1.0: Se unifica la escala entre Resistente y Muy Resistente para evitar redundancias).*

* **Vulnerable:** El usuario **no se beneficia** de la `Red. Física` contra ese ataque ($0$ mitigación) y la pieza pierde **el doble de durabilidad** ($2$ puntos).
* **Débil:** La `Red. Física` aplica solo la **mitad de su eficacia** (redondeado hacia abajo).
* **Normal:** La `Red. Física` se aplica al **completo** ($100\%$).
* **Resistente:** La `Red. Física` aumenta su eficacia en un **$+50\%$** (redondeado hacia abajo. *Ej.: Una Malla con $+4$ pasa a mitigar $6$ de daño Cortante*).
* **Muy Resistente:** El daño físico recibido se reduce a **$0$** de forma automática y la pieza **no pierde durabilidad**.

---

## 3. Requisitos de Brutalidad y Penalizadores por Pieza

Llevar metal sobre el cuerpo exige fuerza bruta. **Los requisitos de Brutalidad se suman** por cada pieza equipada que los exija.
* *Ejemplo:* Llevar un Peto de Placas ($2\text{ Br}$) + Guantes de Placas ($1\text{ Br}$) exige tener un total de **$3\text{ Brutalidad}$**.

> **⚠️ Sobrecarga (Requisitos no cumplidos):** Si un personaje equipa piezas cuya suma de requisitos supera su puntuación actual de **Brutalidad**, **las penalizaciones de TODAS las piezas que requieran Brutalidad se duplican**.

| Tipo | Cabeza | Pecho | Guantes | Piernas |
| :--- | :--- | :--- | :--- | :--- |
| **Tela** | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* |
| **Cuero** | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* | *Sin req. ni penaliz.* |
| **Malla** | *Sin req. ni penaliz.* | **Req:** $1\text{ Brutalidad}$<br>**Pen:** $-1\text{ Mov}$, $-1\text{ Acrobacias}$, $-1\text{ Def. Ágil}$ | **Req:** Sin requisito<br>**Pen:** $-1\text{ Juego de Manos}$ | **Req:** $1\text{ Brutalidad}$<br>**Pen:** $-1\text{ Mov}$, $-1\text{ Acrobacias}$, $-1\text{ Def. Ágil}$ |
| **Placas** | **Req:** $1\text{ Brutalidad}$<br>**Pen:** $-1\text{ Percepción}$, $-1\text{ Acrobacias}$, $-1\text{ Def. Ágil}$ | **Req:** $2\text{ Brutalidad}$<br>**Pen:** $-5\text{ Mov}$, $-2\text{ Acrobacias}$, $-4\text{ Def. Ágil}$, $-4\text{ Sigilo}$ | **Req:** $1\text{ Brutalidad}$<br>**Pen:** $-2\text{ Juego de Manos}$, $-1\text{ Acrobacias}$ | **Req:** $2\text{ Brutalidad}$<br>**Pen:** $-5\text{ Mov}$, $-2\text{ Acrobacias}$, $-4\text{ Def. Ágil}$, $-4\text{ Sigilo}$ |

---

## 4. Mejoras: Refuerzos y Combinación de Piezas

Un aventurero puede personalizar cada ranura de armadura mediante **dos vías excluyentes entre sí**:

### Vía A: Refuerzos (Recubrimientos)
Se puede aplicar **un único recubrimiento** a una pieza base (salvo si la pieza es de calidad *Obra Maestra*, que permite un segundo recubrimiento).

| Recubrimiento | Bonificación | Penalización / Requisito | Profesión Requerida |
| :--- | :--- | :--- | :--- |
| **Refuerzo de Cuero** | $+1\text{ Red. Física}$<br>$+1\text{ Durabilidad}$ | Ninguna | Peletería (Nv. 1+) |
| **Refuerzo de Malla** | $+2\text{ Red. Física}$<br>$+2\text{ Durabilidad}$ | $-1\text{ Def. Ágil}$ | Herrería (Nv. 1+) |
| **Refuerzo de Placa** | $+3\text{ Red. Física}$<br>$+3\text{ Durabilidad}$ | **Req:** $+1\text{ Brutalidad}$<br>**Pen:** $-2\text{ Def. Ágil}$, $-1\text{ Mov}$ | Herrería (Nv. 2+) |

### Vía B: Combinación de Piezas (Capas)
Consiste en superponer **2 tipos distintos de armadura** en una misma ranura (por ejemplo, llevar un gambesón de *Tela* bajo una cota de *Malla*), sumando las bonificaciones de `Red. Física`, `Red. Mágica` y `Durabilidad` de ambas.
* **Restricciones:** Máximo $2$ tipos por ranura. No se pueden combinar dos piezas iguales, **no se pueden combinar Malla y Placas entre sí**, y una pieza combinada **no admite recubrimientos**.
* **Afinidad al daño (Balance v1.0):** Al combinar dos piezas, prevalece la resistencia/vulnerabilidad de la **capa exterior** (la más pesada), aunque el daño restante tras mitigar la primera capa pasa a la segunda.

| Capa 1 \ Capa 2 | Tela | Cuero | Malla | Placa |
| :--- | :---: | :---: | :---: | :---: |
| **Tela** | *No permitido* | Sin penalización | Sin penalización | Sin penalización |
| **Cuero** | Sin penalización | *No permitido* | Duplica efectos negativos | Duplica efectos negativos |
| **Malla** | Sin penalización | Duplica efectos negativos | *No permitido* | *No permitido* |
| **Placa** | Sin penalización | Duplica efectos negativos | *No permitido* | *No permitido* |

---

## 5. Escudos

Los escudos son piezas defensivas activas que ocupan una mano y permiten realizar maniobras de **Defensa Robusta (Bloquear)**.

### Mecánica de Bloqueo y Absorción
* **Uso Consecuente:** Para que un escudo proteja al personaje o absorba daño, el jugador debe **declarar y rolear explícitamente que bloquea** con él en su fase defensiva.
* **Absorción de Daño (Balance v1.0):**
  1. Si el personaje **tiene éxito** en su tirada de *Defensa Robusta*, bloquea el golpe por completo: el personaje recibe $0$ daño y el escudo pierde **$1\text{ punto}$ de Durabilidad** (si el ataque era de un arma *Contundente* pesada o con *Superfuerza*, pierde $2$).
  2. Si el personaje **falla** su tirada de *Defensa Robusta* (habiendo declarado bloqueo), el escudo interviene como última barrera: el daño que fuera a sufrir el personaje se redirige a la **Durabilidad del escudo**, restando la `Red. Física` del escudo a dicho daño. Si el daño excede la durabilidad restante del escudo, este se **ROMPE** y el daño sobrante impacta directamente en el personaje.

| Tipo de Escudo | Durabilidad | Red. Física | Golpe con Escudo | Requisitos | Penalizaciones |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Ligero** *(Rodela/Broquel)* | $10$ | $+1$ | $1\text{d}4 + \text{Brutalidad}$ | Ninguno | Ninguna |
| **Medio** *(Escudo de lágrima)* | $15$ | $+2$ | $1\text{d}6 + \text{Brutalidad}$ | $+1\text{ Brutalidad}$ | $-1\text{ Def. Ágil}$, $-1\text{ Acrobacias}$ |
| **Pesado** *(Pavés / Escudo torre)* | $20$ | $+3$ | $1\text{d}8 + \text{Brutalidad}$ | $+2\text{ Brutalidad}$ | $-4\text{ Def. Ágil}$, $-4\text{ Acrobacias}$, $-2\text{ Mov}$ |

---

## 6. Creación y Reparación Artesanal (Crafting)

Para fabricar armaduras o escudos en partida se siguen las reglas del sistema de profesiones: disponer de la **estación de trabajo** (fragua, telar, mesa de peletería o carpintería), los **materiales** según su rareza y superar **3 tiradas técnicas** de $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT del material**.

### Profesiones y Coste de Materiales por Pieza
* **Sastrería** *(Tela)* · **Peletería** *(Cuero y Refuerzos de Cuero)* · **Herrería** *(Malla, Placas, Refuerzos metálicos y Escudos metálicos)* · **Carpintería** *(Escudos de madera)*.

| Pieza / Objeto | Unidades de Material Base | Material Secundario / Componente |
| :--- | :---: | :--- |
| **Guantes** | $2\text{ unidades}$ | $1\text{ unidad}$ de hilo, tiras de cuero o remaches |
| **Cabeza** | $3\text{ unidades}$ | $1\text{ unidad}$ de acolchado interior |
| **Piernas** | $4\text{ unidades}$ | $2\text{ unidades}$ de correas o hebillas |
| **Pecho** | $6\text{ unidades}$ | $2\text{ unidades}$ de acolchado y correas |
| **Refuerzo (Recubrimiento)** | $2\text{ unidades}$ | $1\text{ unidad}$ de remaches o hilo reforzado |
| **Escudo (Ligero / Medio / Pesado)** | $2\text{ / }4\text{ / }6\text{ unidades}$ | $1\text{ / }2\text{ / }3\text{ unidades}$ de agarre y refuerzo de borde |

### Impacto de la Calidad en Armaduras y Escudos
El resultado acumulado de los 3 pasos de fabricación determina el acabado de la pieza:
* **Defectuoso ($\le 2$):** La pieza pierde durabilidad el doble de rápido (o sufre $-1$ a su `Red. Física` / `Red. Mágica`).
* **Estándar ($3 - 5$):** Estadísticas base exactas de las tablas de esta guía.
* **Superior ($6 - 8$):** Otorga **$+1$ a la Durabilidad máxima** o **$+1$ a la Reducción** (a elección del artesano al finalizar la pieza).
* **Obra Maestra ($9 - 12$):** Otorga **$+2$ a la Durabilidad máxima** y permite añadir **1 ranura de recubrimiento adicional** sin penalización de movimiento/agilidad.
* **Reliquia Artesanal ($13+$):** Otorga **$+3$ a la Durabilidad máxima**, **$+1$ a su Reducción base** y **1 propiedad pasiva menor** aprobada por el Máster (ej. *Aligerada*: reduce penalización en $1$; *Templada*: elimina una debilidad física).

### Reparación en Campamento o Taller
* **Requisitos:** Nivel 1 en la profesión correspondiente y **$1\text{ unidad}$ del material base** (retales, cuero curtido, lingotes o tablones).
* **Tirada:** $1\text{d}20 + \text{Sabiduría} + \text{Nivel de Profesión}$ contra la **DT del material**.
* **Efecto:** Restaura toda la durabilidad de la pieza y elimina el estado **ROTA**. En un resultado **Crítico**, otorga $+1$ de mitigación temporal hasta recibir el siguiente golpe.

---

## 7. Guía de Implementación en TRP3 Extended

Para que el **Gran Addon de las Cosas** reconozca automáticamente tus piezas de equipo, calcula tus penalizadores y gestione la durabilidad, debes crear los objetos en **TRP3 Extended** siguiendo esta sintaxis estricta:

### Paso 1: Crear el Objeto Base
1. Abre la base de datos de objetos extendidos (**Extended objects database**).
2. Haz clic en **Create item** y selecciona **Blank item**.
3. En **Item quality**, selecciona la calidad acorde al acabado (por defecto `Common` para equipo estándar).
4. En **Item name**, escribe el nombre rolero de tu pieza (ej. *Cota de mallas de Ventormenta*).
5. Elige el **Icono** que desees y marca obligatoriamente la casilla **Wearable** dentro de *Gameplay attributes*.

### Paso 2: Sintaxis Obligatoria en los Tooltips
El addon lee los campos personalizados del tooltip para identificar el tipo de equipo. **Respeta mayúsculas, espacios y guiones:**

#### Para Armaduras:
* **Tooltip left custom text:** Escribe el tipo de armadura y, si lleva recubrimiento, añade `: Refuerzos-Tipo`.
  * *Ejemplos válidos:*
    * `Tela`
    * `Cuero: Refuerzos-Malla`
    * `Malla: Refuerzos-Cuero`
    * `Placa`
    * `Placa: Refuerzos-Placa`
* **Tooltip right custom text:** Escribe la ranura exacta a la que pertenece:
  * Valores válidos: `Cabeza`, `Pecho`, `Manos`, `Piernas` *(Nota: Usa `Manos` para los guantes)*.

#### Para Escudos:
* **Tooltip left custom text:** Escribe la categoría del escudo:
  * Valores válidos: `Ligero`, `Medio`, `Pesado`.
* **Tooltip right custom text:** Escribe exactamente:
  * Valor válido: `Escudo`

### Paso 3: Equipar la Pieza
1. Pulsa **Save** para guardar el objeto.
2. Búscalo en tu listado, haz **clic derecho > Add to main inventory**.
3. Abre tu bolsa de TRP (clic izquierdo en el icono de bolsa) y tu ventana de equipo (clic derecho en el mismo icono), y arrastra la pieza a su ranura correspondiente.