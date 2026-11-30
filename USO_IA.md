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
| 2 | `percepcion/stt.py` | transcripción con `whisper-1` y confianza derivada de `avg_logprob` / `no_speech_prob` | lo mantuve, pero el filtro propuesto para audio sin voz (comprobar texto vacío) no funcionaba: ver abajo |
| 2 | `percepcion/vision.py` | prompt de inspección con catálogo cerrado de tipos de evidencia (v1) | lo reescribí entero tras medir un falso positivo sistemático: ver abajo |
| 2 | `percepcion/validaciones.py` | validaciones de formato y tamaño, y la idea de medir nitidez con `FIND_EDGES` | cambié la fórmula de calidad tras comprobar que le daba 0.443 a una foto desenfocada (D8), y agregué el rechazo por calidad antes de llamar a la API |
| 3 | `tools.py` | estructura de las tres tools con contratos pydantic y códigos de error | exigí que la aprobación fuera un argumento de la tool y no una comprobación del orquestador (D12), abrí la base en modo `ro` en las consultas (D13) y añadí la idempotencia por `run_id` (D14) |
| 3 | `tests/test_tools.py` | pruebas del camino feliz de cada tool | agregué los casos que de verdad importan: que la falta de aprobación y el rechazo **no dejen rastro en la base**, que `UNIDAD_NO_EXISTE` y `SIN_TELEMETRIA` no se confundan, y que la base en modo `ro` rechace un `UPDATE` |
| 4 | `agente/politica.py` | estructura de reglas con motivos y detección de discrepancias | separé el **piso de reglas** de la propuesta del modelo tras ver que una propuesta dura tapaba la contradicción de B-23; y añadí los dos cierres hacia `NO_DECIDIR` |
| 4 | `agente/instrucciones.py` | ficha del agente y reglas de autoridad entre fuentes | reescribí a v2 con la escala de proporción después de medir que escalaba 5 de 7 casos |
| 4 | `memoria.py` | expediente en JSONL con ventana | añadí el interruptor `--sin-memoria`, que es lo que permite demostrar que la memoria cambia la decisión en vez de afirmarlo |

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

### Caso 1 · El prompt de visión que inducía el hallazgo (Hito 2)

- **Qué propuso:** un prompt de inspección que pedía "reportar lo que se observa" con un
  catálogo cerrado de tipos de evidencia dominado por fallas (fuga de aceite, de
  refrigerante, desgaste, correa dañada…), con `SIN_HALLAZGO` como una opción más de la
  lista. Parecía correcto y producía salidas bien formadas.
- **Por qué no servía:** clasificó `FUGA_ACEITE` con confianza 0.65–0.75 en **tres**
  imágenes, dos de ellas sin ninguna fuga: un motor recién lavado y seco, y un charco de
  líquido incoloro. El sistema habría propuesto inmovilizar buses sanos, y la confianza
  alta habría hecho parecer fiable el error.
- **Cómo lo corregí:** probé con un caso negativo (la foto del motor limpio) en vez de
  validar solo con la foto de la fuga real. Al ver el mismo resultado en las tres,
  descarté mi hipótesis inicial (que la imagen no estaba limpia) y reescribí el prompt
  (`vision-v2`): describir la escena antes de clasificar, citar evidencia concreta para
  afirmar una fuga, declarar las alternativas descartadas y agregar la categoría
  `FLUIDO_NO_IDENTIFICADO`. Evidencias 7 y 8.

### Caso 2 · El filtro de audio sin voz que no filtraba nada (Hito 2)

- **Qué propuso:** marcar la transcripción como inválida cuando el texto viniera vacío.
- **Por qué no servía:** con ruido de taller sin voz, Whisper no devuelve texto vacío:
  **alucina** una frase plausible ("Subtítulos realizados por la comunidad de Amara.org",
  frecuente en sus datos de entrenamiento). El filtro la dejaba pasar como evidencia
  válida, y el agente habría razonado sobre una frase inventada.
- **Cómo lo corregí:** usando `no_speech_prob`, que en ese audio llegó a 0.808 frente a
  menos de 0.01 en las notas de voz reales. Decisión D10. Evidencia 9.

### Caso 3 · La caché que mentía en la latencia (Hito 2)

- **Qué propuso:** devolver el objeto guardado tal cual al acertar en la caché.
- **Por qué no servía:** el objeto guardado trae la latencia de la llamada original, así
  que el sistema informaba 14 961 ms junto a la etiqueta "desde caché" para una operación
  que tardó 3 ms. Toda la observabilidad del Hito 5 habría quedado inflada.
- **Cómo lo corregí:** `latencia_ms` pasó a medir el costo real de la caché y la original
  se conserva en `latencia_original_ms`. Decisión D11. Evidencia 11.

### Caso 4 · El agente que inmovilizaba casi todo (Hito 4)

- **Qué propuso:** unas instrucciones de agente bien estructuradas —rol, autoridad entre
  fuentes, formato de salida, límites— que parecían completas.
- **Por qué no servía:** sobre los casos de prueba, el agente propuso `INMOVILIZAR` en 5 de
  7, incluida una unidad cuya única evidencia era una presión 0.27 bar por debajo del
  mínimo y un chirrido que el propio mecánico describió como leve. Un sistema que
  inmoviliza todo no ayuda a decidir, y además dejaba sin margen a la memoria.
- **Cómo lo corregí:** en vez de insistir en el prompt, me pregunté qué dato le faltaba. No
  podía distinguir una desviación de 0.8 °C de una de 6.1 °C porque nadie se lo decía. Se
  arregló con dos cambios: la tool de telemetría ahora calcula el margen en unidades
  físicas y lo clasifica MARGINAL / CLARA / GRAVE (D16), y las instrucciones v2 añaden la
  escala de proporción (D15). Evidencia 22.

**Patrón común de los cuatro:** el código propuesto funcionaba y producía salidas creíbles.
Lo que falló fue la verificación, y los tres se detectaron probando el caso en que el
sistema **no** debía encontrar nada.
