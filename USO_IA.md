# Declaración de uso de IA · C-33 · semilla 9535

Registro por categorías, no por prompt. Se completa a medida que avanza el proyecto, no al
final. El enunciado exige además **al menos un caso en que la herramienta se equivocó**.

## Herramientas y para qué

| Herramienta | Para qué la uso |
|---|---|
| Claude (Claude Code) | transcribir el enunciado, discutir la arquitectura, escribir código base y documentación, revisar coherencia entre documentos |
| OpenAI (API) | parte del producto, no del desarrollo: STT, visión, razonamiento del agente y TTS (desde el Hito 2) |

## Qué código sugerido incorporé

| Hito | Archivo / función | Qué venía sugerido | Qué cambié y por qué |
|---|---|---|---|
| 1 | `escenario.py` · `construir_escenario()` | estructura de dataclasses y el patrón de un único `random.Random(semilla)` con el orden de llamadas documentado | mantuve el patrón, pero agregué `smoke_test.py` fijando valores concretos del escenario: documentar el orden no evita que se rompa, una prueba sí (D2) |
| 1 | `escenario.py` · `estado_operativo_inicial()` | inmovilizar en la carga cualquier unidad con orden de frenos abierta | lo rechacé: dejaba el caso B-09 sin decisión que tomar y no refleja un taller real. Quedó el estado intermedio `EN_OBSERVACION` (D5) |
| 1 | `cargar_datos.py` | esquema SQLite y carga por `executemany` | agregué claves foráneas, la columna `run_id` para la idempotencia de la tool de acción del Hito 3, y la separación entre órdenes `HISTORICO` y `AGENTE` |

## Decisiones propias que la IA no habría tomado

- **Qué escenario del dominio usar como caso base, de contradicción y de memoria.** La semilla
  produjo diez unidades; elegir B-14 para el video, B-23 para la contradicción y B-18 para la
  memoria salió de leer la tabla generada y de pensar qué hace interesante cada caso.
- **Leer el patrón de las tres Scania** (todas con presión baja por el umbral que les tocó)
  como un problema de umbral o de sensor, y convertirlo en caso de prueba en vez de aceptar
  tres alertas simultáneas.
- **El valor por defecto del timeout del HITL:** `RETENIDA_PREVENTIVA`, es decir, que al no
  responder nadie el sistema proteja la seguridad y no la operación.

## Cuando la IA se equivocó

> Pendiente de completar con casos reales. Candidato del Hito 1: la propuesta de inmovilizar
> en la carga de datos (ver arriba), que habría anulado el caso B-09.
> *(Se completa durante los hitos 2 a 6; "la IA siempre acertó" se considera no cumplido.)*
