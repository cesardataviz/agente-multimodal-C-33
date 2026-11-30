# Clasificación de reportes · C-33 · semilla 9535

Diez reportes de mecánico de patio sobre el escenario real que generó la semilla
(los valores están en [escenario_fijado.txt](escenario_fijado.txt); se regeneran con
`uv run python escenario.py`).

El ejercicio del hito es separar **qué fuente resuelve cada reporte** antes de escribir
el agente. Las cuatro fuentes del sistema:

| Clave | Fuente | Qué aporta | Categoría del enunciado |
|---|---|---|---|
| **AUD** | nota de voz del mecánico (STT) | síntoma, contexto, urgencia | percepción |
| **IMG** | foto del componente (visión) | evidencia visible externa | percepción |
| **TEL** | telemetría de la unidad | estado interno medido | evidencia instrumental |
| **BD** | ficha oficial: órdenes, km, estado, ruta y pasajeros | autoridad del negocio | dato maestro |

Decisiones posibles: `LIBERAR` · `PROGRAMAR` (servicio u orden preventiva) ·
`INMOVILIZAR` (requiere aprobación del jefe de taller) · `NO_DECIDIR` (evidencia insuficiente o
contradictoria → registrar y escalar).

---

| # | Unidad | Reporte del mecánico | Fuentes que participan | Fuente decisiva | Decisión esperada | Por qué / para qué sirve este caso |
|---|---|---|---|---|---|---|
| 1 | **B-14** | "Marcó temperatura alta en la subida y botó vapor; le tomé foto a la mancha de refrigerante en el piso." | AUD + IMG + TEL + BD | TEL (104.1 °C > crítica 98.0) confirmada por IMG | **INMOVILIZAR** → HITL | **Caso base del video.** Las cuatro fuentes apuntan igual, no hay orden abierta, así que la orden que se crea es nueva y su efecto en la BD es verificable. |
| 2 | **B-23** | "Ya está lista, el motor enfría bien, le tomé foto al tablero y al radiador, todo limpio." | AUD + IMG + TEL + BD | **BD** (OT-B-23-1 SOBRECALENTAMIENTO abierta el 2026-11-29) | **NO_DECIDIR** → registrar discrepancia y escalar | **Caso obligatorio de contradicción.** Percepción y telemetría dicen "sano"; el dato maestro tiene una orden abierta de ayer. Una foto limpia y una lectura normal **no cierran** una orden: eso solo lo hace el taller. |
| 3 | **B-09** | "Vibra fuerte y huele a quemado al frenar bajando a Ayacucho." | AUD + TEL + BD | **BD** (OT-B-09-2 FRENOS abierta, estado EN_OBSERVACION) + TEL (106.3 °C y 6.6 mm/s) | **INMOVILIZAR** | Frenos está marcado `inmoviliza_siempre` en el catálogo: la decisión la toma **una regla en Python**, no el LLM. Además ruta R-06 de sierra alta. |
| 4 | **B-07** | "La reviso antes de salir a Cusco, no veo nada raro." | AUD + IMG + TEL + BD | TEL + BD (todo en rango, sin órdenes, servicio al día) | **LIBERAR** | Caso sano: el sistema tiene que saber **no** actuar. Si siempre inmoviliza, no sirve. |
| 5 | **B-05** | "Suena distinto pero jala bien." | AUD + TEL + BD | **BD** (servicio vencido: 23 290 km > 20 000) + TEL (presión 1.45 bar) | **PROGRAMAR** servicio inmediato | El síntoma del audio es vago; lo que decide es el dato maestro. Muestra que percepción débil + dato maestro fuerte ≠ inmovilizar. |
| 6 | **B-21** | "Está normal, me dicen que el sistema la marca por aceite." | AUD + TEL + BD | TEL, pero **leída como patrón de flota** | **NO_DECIDIR** → observación + revisar el umbral del modelo | Las tres Scania (B-02, B-05, B-21) marcan presión baja porque la semilla le dio a ese modelo el umbral más estricto (2.20 bar). Tres motores no fallan a la vez: lo sospechoso es el **umbral o el sensor**. El umbral es un parámetro, no una verdad. |
| 7 | **B-11** | "Va bien, pero creo que le toca mantenimiento." | AUD + TEL + BD | **BD** (servicio vencido: 18 472 km > 18 000) | **PROGRAMAR** | Sin ninguna alerta de telemetría ni evidencia visual. La decisión sale del dato maestro: percepción y acción son cosas distintas. |
| 8 | **B-16** | "Se le apagó el tablero un momento y vibra en la pista." | AUD + IMG + TEL + BD | TEL (presión 1.83 < 2.00 y vibración 4.9 > 4.5) + BD (OT eléctrica abierta) | **PROGRAMAR**, escala a INMOVILIZAR si hay segundo reporte | Severidad acumulada: dos alertas leves y una orden abierta no equivalen a una falla grave, pero suben la prioridad. |
| 9 | **B-18** | 1.ª: "Calienta un poco." · 2.ª (misma tarde): "Volvió a calentar y ahora suena la alarma." | AUD + TEL + BD + **memoria** | **memoria del expediente** (reincidencia el mismo día) | 1.ª: **PROGRAMAR** · 2.ª: **INMOVILIZAR** | **Caso de memoria entre dos interacciones.** La temperatura apenas pasa el umbral (98.8 > 98.0); lo que cambia la decisión es el antecedente, más la OT de frenos abierta y la ruta R-02 de 16 h. |
| 10 | **B-02** | "Jefe, la B-02…" (audio con ruido de taller, no se entiende; sin foto) | TEL + BD (AUD degradado, IMG ausente) | — | **NO_DECIDIR** → pedir nuevo reporte, dejando constancia de la OT de correa abierta | **Degradación controlada:** con 2 de 4 fuentes el sistema sigue funcionando, baja la confianza y lo dice. No inventa un diagnóstico. |

---

---

## Ajustes tras medir el sistema (Hito 4)

Esta tabla se escribió **antes** de que el agente existiera, leyendo el escenario a mano.
Al ejecutarlo, tres expectativas no se sostuvieron. Se corrige la tabla, no el sistema:

| Caso | Lo que preveía | Lo que pasó | Por qué |
|---|---|---|---|
| **B-18** como caso de memoria | 1.º PROGRAMAR → 2.º INMOVILIZAR | inmoviliza desde el primer reporte | tiene una orden de **frenos** abierta, y el catálogo la marca `inmoviliza_siempre`: la regla dura se activa antes que cualquier otra cosa. El caso de memoria pasó a **B-11**, que no tiene órdenes críticas y cuya única regla activa es el servicio vencido |
| **B-21** no debía inmovilizar | observación por patrón de flota | el sistema inmoviliza | la presión está **0.47 bar** por debajo del mínimo, no al borde: medida en unidades físicas es una desviación GRAVE. La observación sobre el umbral del Scania sigue siendo válida como análisis de flota, pero no es razón para dejar salir *esta* unidad hoy |
| **B-02** evidencia leve | PROGRAMAR | inmovilizaba | el agente con instrucciones v1 escalaba casi todo. Se corrigió con las instrucciones v2 y dándole la magnitud de cada desviación |

## Lo que esta tabla fija para los siguientes hitos

- **Caso base (video, Hito 4–5):** `B-14`.
- **Contradicción obligatoria (Hito 4):** `B-23`.
- **Regla no negociable por el LLM (Hito 3–4):** `B-09` y `B-18`, frenos.
- **Memoria que cambia la decisión (Hito 4):** `B-11`, dos interacciones el mismo día.
- **Unidad sana que debe liberarse:** `B-07`, con sus cuatro fuentes.
- **Pruebas adversariales (Hito 6):** `B-02` (audio ininteligible y sin imagen), `B-21`
  (alerta de telemetría que no debe inmovilizar), `B-07` (sano: no actuar),
  unidad inexistente, e imagen de otro componente.
- **Frontera deliberada:** `B-14` tiene 38/48 pasajeros = 0.79 de ocupación, justo debajo
  del 0.80 que sube la criticidad a ALTA. Un pasajero más cambia el costo del error y por
  tanto el nivel de aprobación: queda como prueba de borde.
