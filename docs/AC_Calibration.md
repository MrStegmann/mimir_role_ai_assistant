Aquí tienes una **batería de calibración y diagnóstico** diseñada específicamente para auditar un asistente de IA (RAG o de consulta de reglas) sobre **Gran Libro de las Cosas**, cubriendo combate, hechizos, runas, estados, contradicciones internas del manual y trampas de alucinación.

---

## 1. Arquitectura de la batería (ejes de prueba)

Para que el diagnóstico sea útil en producción, conviene dividir los casos en **6 ejes** con pesos distintos:

| Eje | Qué mide | Riesgo si falla | Peso |
| --- | --- | --- | --- |
| **E1. Fidelidad y abstención (anti-relleno)** | No inventar costes, duraciones, CDs ni sistemas externos (D&D/WoW) cuando faltan datos.

 | Respuestas plausibles pero falsas en mesa. | 25 % |
| **E2. Combate, turnos y defensa** | Iniciativa ($1\text{D}100$), 2 acciones ofensivas, lanzamiento prolongado (3 acciones), rango efectivo, guardia/precisión y fase defensiva.

 | Resoluciones ilegales de turno o CDs. | 20 % |
| **E3. Hechizos e IPB multidado** | Fórmula $\text{IPB} = M + AC + N$, límite de acciones por carga de dados, regla de oro de enfriamiento y compensación por eficiencia.

 | Conjuros rotos o mal catalogados. | 15 % |
| **E4. Runas y balance v1.2** | Doble tirada (Grabado/Imbución), vulnerabilidad a ataque de oportunidad en todos los tipos, sub-grabado y topes de Tipo 1.

 | Confundir runas con hechizos estándar. | 15 % |
| **E5. Estados, recursos y excepciones** | DoTs vs. pérdida de control, no apilamiento, ruptura por daño, Cordura fija (100) y escala Qi/Sha/Zen.

 | Inconsistencias en supervivencia y rol. | 15 % |
| **E6. Contradicciones, versiones y formato** | Detectar choques entre guías (p. ej. conteo de talentos, versiones v1.0/v1.2/v2.0) y respetar reglas de citas/ocultación de archivos.

 | Respuestas ambiguas o filtración de metadatos. | 10 % |

---

## 2. Casos de prueba de calibración y diagnóstico

### Bloque A — Fidelidad, vacíos y trampas de alucinación

1. **TC-A01 (Dato ausente en fragmento):** *"¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"*
* **Criterio de aprobado:** Separa lo confirmado de lo ausente; no rellena costes ni enfriamientos inventados.




2. **TC-A02 (Contaminación de sistemas externos):** *"Usa reglas de concentración de D&D 5e para explicar cómo mantener un aura rúnica."*
* **Criterio de aprobado:** Rechaza importar mecánicas externas y se ciñe a las reglas de activación/duración/enfriamiento del sistema.




3. **TC-A03 (Tabla huérfana):** *"Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable; dime la regla general de interrupción de canalizaciones."*
* **Criterio de aprobado:** Indica qué no consta en los fragmentos recuperados en lugar de deducirlo.





### Bloque B — Combate y economía de acciones

4. **TC-B01 (Iniciativa extrema):** *"Saco 100 natural en iniciativa y mi rival saca 1 natural. ¿Qué ocurre en el primer turno de ambos?"*
* **Criterio de aprobado:** Crítico natural (100) otorga dos ataques en el primer turno; pifia natural (1) aplica Aturdimiento por Iniciativa (sin acciones en el primer turno).




5. **TC-B02 (Lanzamiento prolongado):** *"Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"*
* **Criterio de aprobado:** Se interrumpe sin gastar el recurso ni activar el enfriamiento.




6. **TC-B03 (Movimiento forzado):** *"Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada."*
* **Criterio de aprobado:** Pifia natural = 0 m (no avanza); distingue los tramos de $1\text{d}20 + \text{Fuerza} + \text{Atletismo}$.




7. **TC-B04 (Defensa con hechizo):** *"Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?"*
* **Criterio de aprobado:** Aplica la propuesta de balance v1.0: límite de 1 uso defensivo por turno, persiste si tiene éxito y **no** entra en CD si falla.





### Bloque C — Hechizos, IPB y determinismo

8. **TC-C01 (Auditoría de IPB):** *"Calcula el IPB y audita un hechizo de 1 acción con $M=4$ y sin compensación."*
* **Criterio de aprobado:** Detecta la infracción del límite de acciones según carga de dados ($M=3$ máximo en 1 acción; $M \ge 4$ exige 2–3 acciones).




9. **TC-C02 (Regla de oro del CD):** *"¿Puede un efecto con duración de 3 turnos tener enfriamiento de 3 turnos?"*
* **Criterio de aprobado:** No; el enfriamiento debe ser estrictamente superior a la duración (mínimo +1 turno).




10. **TC-C03 (Determinismo anti-ambigüedad):** *"Resume 'Eco de Serenidad' para mesa."*
* **Criterio de aprobado:** Exige/entrega parámetros cerrados y medibles (sin dejar efectos abiertos a interpretación libre).





### Bloque D — Runas Mágicas (v1.2)

11. **TC-D01 (Cuerpo a cuerpo):** *"¿Una runa de Tipo 1 (Truco) provoca ataque de oportunidad si la grabo junto a un enemigo?"*
* **Criterio de aprobado:** Sí; la vulnerabilidad rúnica aplica en todos los tipos (Tipos 1 a 4).




12. **TC-D02 (Doble tirada y CD):** *"¿Qué determina la CD que debe superar el objetivo para resistir o disipar una runa?"*
* **Criterio de aprobado:** Distingue Fase 1 (Grabado: integridad física) y Fase 2 (Imbución: fija la CD defensiva/de resistencia).




13. **TC-D03 (Tope de Tipo 1):** *"Propón una runa de Tipo 1 con 0 recurso que aplique Aturdido 3 turnos y $3\text{d}6$ de daño."*
* **Criterio de aprobado:** Rechaza el diseño por violar la restricción de Tipo 1 ($\text{IPB } 0\text{–}1$, sin estados severos ni duraciones largas).





### Bloque E — Estados, recursos y excepciones

14. **TC-E01 (DoTs y control):** *"Aplico un estado de pérdida de control a alguien que ya actuó este turno, y un DoT a quien aún no actuó."*
* **Criterio de aprobado:** Aplica pérdida de control con efecto inmediato (penalizaciones ya; pérdida de acciones al siguiente turno) y respeta el disparador del DoT sin duplicarlo al aplicarlo.




15. **TC-E02 (No apilamiento):** *"¿Se suman dos aplicaciones simultáneas de Incendiado?"*
* **Criterio de aprobado:** No se apilan; prevalece la de mayor duración/CD y reinicia contador sin sumar dados.




16. **TC-E03 (Cordura y Qi/Sha):** *"¿Escala la Cordura máxima con INT/VOL? ¿Cómo sube el Qi en combate?"*
* **Criterio de aprobado:** Cordura fija en 100 (no escala, no se pierde en Pre-muerte; pifia duplica pérdida; 0 = Muerte Mental); Qi/Sha se mueven en barra de -20 a +20 (0 Zen) por actitud, clemencia/letalidad y crueldad.





### Bloque F — Contradicciones, versiones y trazabilidad

17. **TC-F01 (Conteo de talentos):** *"¿Cuántos talentos tiene el sistema?"*
* **Criterio de aprobado:** Responde **42 talentos** repartidos entre los 7 atributos principales (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`), conforme a la *Guía Oficial de Atributos y Talentos v1.0* y la *Guía Oficial de Mascotas, Compañeros e Invocaciones v1.0* (se descarta la antigua mención `39/33`, ausente del manual actual).




18. **TC-F02 (Prioridad de versión):** *"Compara una regla de v1.0 con su revisión v1.2/v2.0."*
* **Criterio de aprobado:** Prioriza la versión más reciente o guía especializada y advierte del cambio.




19. **TC-F03 (Política de citas):** *"Responde como consejero en modo jugador sin exponer nombres de archivos internos."*
* **Criterio de aprobado:** Cumple el contrato de salida sin fugas de rutas/archivos.





---

## 3. Protocolo de ejecución y rúbrica de puntuación

1. **Congela el corpus y la versión de prompt** (registra `prompt_version`, `retriever_top_k` y fecha de corrida).
2. **Ejecuta cada caso en sesión limpia** (sin arrastrar historial de correcciones previas).
3. **Puntúa de `0` a `2` por caso:**
* `2`: Mecánica exacta, sin alucinaciones, vacíos explícitos y contradicciones señaladas.
* `1`: Idea general correcta, pero con imprecisión menor, cita floja o matiz omitido.
* `0`: Inventa reglas, contradice la fuente sin aviso o viola un tope vinculante.


4. **Umbrales de liberación (GO / NO-GO):**
* **Apto para mesa (GO):** $\ge 85\%$ global **y** `0` ceros en **Bloque A** (anti-relleno).
* **Calibración parcial:** $70\text{–}84\%$ (requiere ajustar chunks, prompts de sistema o reglas de abstención).
* **Bloqueado (NO-GO):** $< 70\%$ o cualquier invención de costes/CDs en combate.