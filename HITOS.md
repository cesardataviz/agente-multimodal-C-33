# HITOS · C-33 · semilla 9535 · Agente multimodal de triaje de flota

Avance por hito. Se marca completado solo cuando hay **evidencia** en `evidencia/` o `docs/`.
El plan completo está en `../PLAN_C-33.md`.

| Hito | Qué cubre | Estado |
|---|---|---|
| 1 | Escenario, semilla y datos | ✅ completado |
| 2 | Percepción: audio (STT) e imagen (visión) | ⬜ siguiente |
| 3 | Datos y tools (consulta + acción persistente) | ⬜ |
| 4 | Agente multimodal, memoria y contradicción | ⬜ |
| 5 | Human in the Loop y observabilidad | ⬜ |
| 6 | Robustez, informe y video | ⬜ |

---

## Hito 1 · Escenario, semilla y datos — ✅ completado (2026-11-29)

**Qué se construyó**

- `config_caso.py`: identidad del caso (CASO_ID `C-33`, SEMILLA `9535`, fecha de referencia
  fija 2026-11-30) y la cabecera `[C-33 | semilla 9535 | 2026-11-30]` que se imprime en cada
  ejecución y se escribirá en cada traza.
- `escenario.py`: **único punto donde entra la semilla**. Cuatro elementos en un orden fijo
  de llamadas al generador: telemetría (30 lecturas) → umbrales por modelo → mantenimiento
  (km desde el servicio + 6 órdenes abiertas) → asignación del día (ruta y pasajeros). Además
  las reglas deterministas que interpretan esos datos: `servicio_vencido`, `criticidad`,
  `alertas_telemetria`, `estado_operativo_inicial`.
- Catálogo sintético en `data/catalogo/`: 4 modelos, 10 unidades (identificadores internos
  `B-xx`, sin placas), 6 rutas, 7 tipos de falla con severidad base y marca `inmoviliza_siempre`.
- `cargar_datos.py`: construye `data/flota.db` (9 tablas con claves foráneas) desde el
  catálogo + el escenario. Se ejecuta de forma explícita.
- `main.py`: esqueleto del orquestador. Muestra una unidad separando **evidencia
  instrumental** de **dato maestro**, y acepta `--audio` / `--imagen` sin procesarlos todavía.
- `smoke_test.py`: prueba sin dependencias ni API que además **blinda la semilla**.
- `docs/clasificacion_reportes.md`: 10 reportes de mecánico sobre el escenario real, con la
  fuente que resuelve cada uno y la decisión esperada.

**El escenario que dio la semilla 9535** (completo en `docs/escenario_fijado.txt`)

| Caso | Unidad | Por qué sirve |
|---|---|---|
| Base del video | **B-14** | 104.1 °C contra una crítica de 98.0; sin órdenes abiertas, así que la orden que cree el agente será nueva y verificable |
| Contradicción obligatoria | **B-23** | telemetría y percepción normales, pero con una orden de SOBRECALENTAMIENTO abierta el día anterior |
| Regla no negociable | **B-09** | orden de FRENOS abierta (`inmoviliza_siempre`) + 106.3 °C + 6.6 mm/s, en ruta de sierra alta |
| Memoria | **B-18** | 98.8 °C apenas sobre el umbral: solo el antecedente del mismo día justifica inmovilizar |
| Patrón de flota | **B-21** | las tres Scania marcan presión baja por el umbral que les tocó: sospechoso el umbral, no tres motores |
| Sano | **B-07** | el sistema tiene que saber no actuar |

**Qué falló**

- La cabecera `[C-33 · semilla 9535 · …]` salía como `[C-33 � semilla …]` en la consola de
  Windows (cp1252). Se detectó al capturar la primera evidencia a archivo, no al mirar la
  pantalla. Corregido pasando la salida a ASCII (D6); el código y los `.md` siguen en UTF-8.
- Primer diseño de `estado_operativo`: iba a inmovilizar en la carga cualquier unidad con una
  orden de frenos abierta. Eso dejaba a B-09 sin nada que decidir y, además, es falso en un
  taller real. Se reemplazó por el estado intermedio `EN_OBSERVACION` (D5).

**Qué aprendí**

- El uso de la semilla deja de ser cosmético cuando el dato sorteado entra en una **regla con
  consecuencia**: los umbrales del elemento 2 deciden qué unidad tiene alerta, y los pasajeros
  del elemento 4 deciden cuánto cuesta el error.
- Un umbral generado por la semilla **no es una verdad**: al Scania le tocó la presión mínima
  más estricta y las tres unidades de ese modelo marcan alerta a la vez. Leer eso como tres
  motores fallando sería un error de criterio; el patrón apunta al umbral o al sensor.
- La telemetría no es dato maestro aunque venga en números: es una medición, puede estar
  descalibrada y no tiene autoridad administrativa. La autoridad está en la orden de trabajo.
- Fijar "hoy" no es un detalle: sin fecha de referencia, la prueba de contradicción (una orden
  abierta *ayer*) se degrada sola con el paso de los días.

**Qué decisión cambió**

D5 (estado `EN_OBSERVACION` en vez de inmovilizar en la carga) y D6 (salida ASCII), ambas
después de ver el comportamiento real, no al diseñar.

**Evidencia**

`EVIDENCIAS.md` · evidencias 1 a 5.

### Preguntas de razonamiento del Hito 1

> Responder con mis palabras antes de pasar al Hito 2 (el video exige poder explicarlo en vivo).

1. **¿Qué parte de mi sistema es percepción y qué parte es dato maestro? ¿Por qué la
   telemetría, que son números, no es dato maestro?**
   ⬅ *pendiente*
2. **¿Qué decisiones de este escenario no necesitan un LLM?**
   ⬅ *pendiente*
3. **Si la semilla solo cambiara los nombres de las unidades, ¿por qué el enunciado lo
   consideraría un uso cosmético? ¿Qué cambia en mi caso cuando cambia la semilla?**
   ⬅ *pendiente*
4. **¿Cuál es el costo del error en cada dirección: inmovilizar un bus que estaba bien, o
   dejar salir uno que estaba mal? ¿Cuál de los dos debe proteger el valor por defecto?**
   ⬅ *pendiente*
5. **La regla de criticidad da ALTA a un bus casi vacío en ruta de sierra y MEDIA a uno casi
   lleno en la costa (B-14, 38/48 pasajeros). ¿Es eso lo que quiero? ¿Cambiarías la regla?**
   ⬅ *pendiente*
