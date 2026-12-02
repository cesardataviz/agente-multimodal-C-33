# HITOS · C-33 · semilla 9535 · Agente multimodal de triaje de flota

Avance por hito. Se marca completado solo cuando hay **evidencia** en `evidencia/` o `docs/`.
El plan completo está en `../PLAN_C-33.md`.

| Hito | Qué cubre | Estado |
|---|---|---|
| 1 | Escenario, semilla y datos | ✅ completado |
| 2 | Percepción: audio (STT) e imagen (visión) | ✅ completado |
| 3 | Datos y tools (consulta + acción persistente) | ✅ completado |
| 4 | Agente multimodal, memoria y contradicción | ✅ completado |
| 5 | Human in the Loop y observabilidad | ✅ completado |
| 6 | Robustez, informe y video | ✅ completado |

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

---

## Hito 2 · Percepción: audio e imagen — ✅ completado (2026-11-29)

**Qué se construyó**

- `percepcion/esquemas.py`: contratos tipados (pydantic). Toda salida de percepción lleva
  `ok`, `confianza`, `latencia_ms` y `codigo_error`. El agente recibirá objetos, no cadenas
  de texto, porque necesita saber cuánto vale cada fuente antes de combinarlas.
- `percepcion/validaciones.py`: validación de **formato** (extensión y archivo que de verdad
  se puede abrir), **tamaño** (límite del proveedor, resolución mínima, duración) y
  **contenido** (nitidez y contraste calculados sobre los píxeles). Ocho códigos de error
  estables. Todo se rechaza *antes* de gastar una llamada.
- `percepcion/stt.py`: transcripción con `whisper-1` en `verbose_json`, con confianza
  derivada de `avg_logprob` y `no_speech_prob` por segmento.
- `percepcion/vision.py`: lectura de la foto con salida estructurada, prompt **versionado**
  (`vision-v2`) y confianza ajustada por la calidad medida de la imagen.
- `percepcion/cache.py`: caché por hash del contenido + modelo + versión del prompt.
  La segunda ejecución del caso base pasó de **18 468 ms a 3 ms**.
- `percepcion/tts.py`: respuesta hablada (el mecánico está en el patio, con guantes).
- `percepcion/__init__.py` · `percibir()`: arma el paquete y aplica la **degradación
  controlada**; si falta una fuente, el sistema sigue, lo declara y baja la confianza.
- `generar_media.py`: material de prueba sintético y reproducible — 6 notas de voz (TTS),
  3 fotos (modelo de imagen), 6 archivos inválidos y un audio de ruido de taller generado
  con la semilla.
- `main.py` ahora procesa las cuatro fuentes y muestra la latencia de cada etapa.
- `smoke_test.py` creció a 18 comprobaciones, incluidas las seis validaciones sin API.

**Qué falló** (tres fallas reales, con evidencia)

1. **La visión reportó una fuga de aceite en un motor limpio y seco.**
   *Hipótesis:* la foto generada no era realmente limpia (el compartimento se ve oscuro).
   *Diagnóstico:* regeneré la foto con un motor recién lavado y el modelo volvió a decir
   `FUGA_ACEITE` (0.75). Probé también el charco incoloro: otra vez `FUGA_ACEITE`, 0.75.
   Tres imágenes, dos sin fuga, la misma categoría y casi la misma confianza.
   *Causa raíz (distinta de la hipótesis):* el prompt inducía el hallazgo — pedía buscar
   fallas y enumeraba tipos de fuga, y `SIN_HALLAZGO` era una opción más en una lista
   dominada por fallas. *Solución:* prompt `vision-v2`, que obliga a describir la escena
   antes de clasificar, exige citar evidencia concreta (color, brillo, extensión, punto de
   goteo) y agrega `FLUIDO_NO_IDENTIFICADO`. Resultado: motor limpio → `SIN_HALLAZGO`,
   charco incoloro → `FLUIDO_NO_IDENTIFICADO`, fuga real → sigue detectada con 0.86.

2. **Whisper inventó texto a partir del ruido del taller.**
   Con un audio de ruido sin voz devolvió *"Subtítulos realizados por la comunidad de
   Amara.org"*, una frase frecuente en sus datos de entrenamiento.
   *Hipótesis:* si no hay voz, el texto vendría vacío — y mi filtro comprobaba justamente
   eso. *Causa raíz:* el modelo alucina texto plausible; el texto vacío no es la señal.
   *Solución:* usar `no_speech_prob`, que en ese audio llegó a **0.808** mientras que en
   las notas de voz reales queda por debajo de 0.01. Hoy el resultado se marca
   `SIN_HABLA_DETECTADA` y el texto se conserva solo para la traza.

3. **La caché mentía en la observabilidad.** Al recuperar un resultado guardado, el sistema
   informaba la latencia de la llamada original (14 961 ms) junto a la etiqueta "desde
   caché". *Solución:* `latencia_ms` pasó a ser el costo real de leer la caché (3 ms) y la
   original se guarda aparte en `latencia_original_ms`.

**Qué aprendí**

- La confianza que un modelo declara sobre sí mismo **no es una medida**: dio 0.65–0.75
  tanto cuando acertaba como cuando inventaba. Lo que sí sirve son las señales del propio
  proceso (`no_speech_prob`, `avg_logprob`) y una verificación calculada aparte (la calidad
  de la imagen en Python).
- Sin un **caso negativo** en el set de pruebas, el sesgo no se ve. Si solo hubiera probado
  la foto con la fuga real, el sistema habría parecido perfecto y habría llegado al video
  con un falso positivo sistemático.
- Un prompt es código y necesita versión: cambiar `vision-v1` por `vision-v2` cambia el
  resultado, así que la versión entra en la clave de la caché.
- Validar antes de llamar no es solo ahorro: convierte un fallo opaco del proveedor en un
  mensaje accionable (`RESOLUCION_INSUFICIENTE`, `CALIDAD_INSUFICIENTE`).

**Qué decisión cambió**

D9 (prompt v2 tras medir el falso positivo) y D10 (umbral de `no_speech`), ambas
provocadas por evidencia, no por diseño previo. D8 recalibró la fórmula de calidad después
de ver que le daba 0.443 a una foto completamente desenfocada.

**Evidencia**

`EVIDENCIAS.md` · evidencias 6 a 12.

### Preguntas de razonamiento del Hito 2

> Responder con mis palabras antes de pasar al Hito 3.

1. **¿Por qué transcribo el audio antes de llamar al agente, en vez de pasarle el audio
   directo? ¿Qué gano y qué pierdo?**
   ⬅ *pendiente*
2. **La confianza de la transcripción sale de `avg_logprob` y `no_speech_prob`. ¿Qué mide
   realmente ese número y qué NO mide?**
   ⬅ *pendiente*
3. **Si la foto dice `SIN_HALLAZGO` y la telemetría marca sobrecalentamiento, ¿cuál de las
   dos tiene razón? ¿Qué debería hacer el sistema?**
   ⬅ *pendiente*
4. **¿Por qué la versión del prompt entra en la clave de la caché?**
   ⬅ *pendiente*
5. **El sistema sigue funcionando con una sola fuente, pero con menos confianza. ¿Dónde
   pondría el límite para decir "con esto no decido"?**
   ⬅ *pendiente*

---

## Hito 3 · Datos y tools — ✅ completado (2026-11-30)

**Qué se construyó**

- `tools.py` con las tres herramientas del agente y su contrato tipado (pydantic):
  - `consultar_unidad()` — **dato maestro**: estado operativo, mantenimiento, órdenes
    abiertas con su catálogo de falla (incluido `inmoviliza_siempre`) y la asignación del
    día con su criticidad.
  - `consultar_telemetria()` — **evidencia instrumental**: últimas lecturas comparadas en
    Python contra los umbrales del modelo, con alertas y tendencia de temperatura.
  - `registrar_orden_trabajo()` — **acción con efecto persistente**: crea la orden y
    cambia el estado de la unidad, en una sola transacción y solo con aprobación humana.
- `demo_tools.py`: recorre las tres tools, incluido el efecto persistente verificado con
  SQL antes y después. Sirve para el bloque de código y de demo del video.
- `tests/` con 17 pruebas sobre una base temporal construida desde la semilla, sin tocar
  `data/flota.db` ni llamar a ningún proveedor.
- `main.py` ahora lee el dato maestro **por tool**, no del escenario en memoria: el
  orquestador y el agente usan el mismo camino a los datos.

**Lo que hace que estas tools no sean triviales**

- **Mínimo privilegio real:** las dos tools de consulta abren SQLite en modo `ro` por URI.
  No es una promesa del prompt: una escritura por ese camino falla en el motor. No existe
  ninguna tool que reciba SQL libre — el agente elige *qué* preguntar, nunca *cómo*.
- **El control vive en la herramienta.** Sin una `Aprobacion` con `aprobado=True`, la tool
  de acción no escribe nada y devuelve `FALTA_APROBACION`. Si el control estuviera solo en
  la interfaz, cualquier otro camino al código podría saltárselo.
- **Idempotencia por `run_id`:** repetir la misma ejecución devuelve `ya_existia=True` y no
  crea una segunda orden. Es la lección del Módulo 3 sobre los efectos secundarios al
  reanudar un flujo pausado, aplicada antes de que exista la pausa.
- **"No existe" ≠ "no hay datos":** `UNIDAD_NO_EXISTE` frente a `SIN_TELEMETRIA`. La
  segunda, en producción, es una alerta por sí sola: un sensor caído.

**Qué falló**

Nada que no estuviera previsto: las pruebas pasaron en la primera ejecución. Lo que sí
cambió respecto del diseño inicial fue el reparto de responsabilidades — `main.py` leía el
dato maestro del escenario en memoria, un camino que el agente nunca va a tener. Se
reemplazó por las tools para que diagrama, código y video describan el mismo sistema.

**Qué aprendí**

- Una tool de consulta y una de acción no se parecen: una puede repetirse sin consecuencia
  y la otra no. Esa diferencia se expresa en el código (modo de apertura de la base,
  aprobación obligatoria, idempotencia), no en un comentario.
- Validar los argumentos contra el catálogo (`tipos_falla`, severidades, estados) evita que
  el agente invente categorías. El modelo propone; el catálogo decide qué es aceptable.
- Poner la aprobación en la firma de la tool obliga a que el HITL del Hito 5 sea real: no
  hay forma de escribir sin pasar por ahí.

**Qué decisión cambió**

D12 (el control en la tool), D13 (solo lectura y sin SQL libre) y D14 (idempotencia por
`run_id`).

**Evidencia**

`EVIDENCIAS.md` · evidencias 13 a 16.

### Preguntas de razonamiento del Hito 3

> Responder con mis palabras antes de pasar al Hito 4.

1. **¿Por qué la aprobación es un argumento de la tool y no una pregunta en la interfaz?**
   ⬅ *pendiente*
2. **¿Qué pasaría sin la idempotencia por `run_id` si el flujo se reanuda después de la
   pausa del Hito 5?**
   ⬅ *pendiente*
3. **¿Por qué no expondría una tool `ejecutar_sql(consulta)` aunque fuera más flexible?**
   ⬅ *pendiente*
4. **`SIN_TELEMETRIA` en una unidad que sí existe: ¿es un error del sistema o información
   del negocio? ¿Qué debería hacer el agente con eso?**
   ⬅ *pendiente*
5. **La comparación contra los umbrales se hace en Python y no se le pregunta al modelo.
   ¿Qué más de mi sistema debería seguir esa misma regla?**
   ⬅ *pendiente*

---

## Hito 4 · Agente multimodal, memoria y contradicción — ✅ completado (2026-11-30)

**Qué se construyó**

- `agente/instrucciones.py`: ficha completa del agente (objetivo, responsabilidades,
  límites, entradas, salidas, herramientas) e instrucciones **versionadas**, hoy en `agente-v2`.
  La versión viaja en cada informe y en cada traza.
- `agente/esquemas.py`: dos objetos separados a propósito — `PropuestaAgente` (lo que dice
  el modelo, probabilístico) y `DecisionFinal` (lo que decide la política, determinista).
- `agente/politica.py`: el núcleo. Cinco reglas con su motivo explícito (R1 orden crítica
  abierta, R2 telemetría según **cuánto** se pasa del umbral, R3 dos fuentes que coinciden,
  R4 servicio vencido, R5 memoria), cuatro detectores de contradicción entre fuentes, y los
  dos cierres que llevan a `NO_DECIDIR`.
- `agente/agente.py`: arma el contexto con las cuatro fuentes más la memoria, llama al
  modelo con salida estructurada, aplica la política y registra la interacción.
- `memoria.py`: expediente por unidad en JSONL, con ventana de 24 h.
- 24 pruebas nuevas (41 en total) sobre política y memoria, **sin API**.

**Las reglas y lo que el modelo no decide**

El agente propone; la política dispone, y **solo puede endurecer**. Si el agente dice
LIBERAR y hay una orden de frenos abierta, la unidad se inmoviliza igual. Todo lo que
cuesta dinero o seguridad —comparar umbrales, leer un flag del catálogo, detectar una
contradicción, escalar por reincidencia— está en Python y deja su motivo escrito.

**Qué falló** (dos hallazgos reales más)

4. **El agente escalaba casi todo.** Con las instrucciones v1 propuso INMOVILIZAR en 5 de
   7 casos, incluida la B-02, cuya única evidencia era una presión 0.27 bar por debajo del
   mínimo y un chirrido que el propio mecánico describió como leve. Un sistema que
   inmoviliza todo no ayuda a decidir, y además dejaba sin margen a la memoria.
   *Causa raíz:* dos cosas, no una. Las instrucciones no decían **cuándo** corresponde cada
   acción, y al agente le faltaba un dato para distinguir gravedades: solo sabía que había
   una alerta, no cuánto se pasaba del umbral.
   *Solución:* instrucciones v2 con la escala de proporción, y la tool de telemetría ahora
   informa el margen en unidades físicas clasificado `MARGINAL` / `CLARA` / `GRAVE`. Después
   del cambio, B-07 se libera, B-23 el propio agente lo manda a `NO_DECIDIR` y B-14 sigue
   inmovilizándose.
5. **La contradicción quedaba tapada por la propuesta del modelo.** En B-23 el agente
   proponía INMOVILIZAR por la orden abierta, y como mi condición miraba la acción ya
   combinada, la discrepancia no llegaba a `NO_DECIDIR`.
   *Solución:* separar el **piso de reglas** (lo que obligan los hechos) de la propuesta del
   modelo. Una contradicción sin resolver no se tapa con que el agente, por su cuenta, haya
   propuesto algo duro.

**Qué aprendí**

- La frontera entre inferencia y acción no se sostiene con un comentario: se sostiene con
  dos objetos distintos y una función que solo puede endurecer.
- Cuando un modelo se equivoca sistemáticamente, antes de cambiarlo conviene preguntarse
  **qué dato le falta**. Aquí no era terquedad: no podía distinguir 0.8 °C de 6.1 °C de
  exceso porque nadie se lo decía.
- Una contradicción entre fuentes tiene que detectarse en código. Un modelo de lenguaje
  tiende a construir una historia coherente: explica la contradicción en vez de señalarla.
- La memoria sirve solo si se puede apagar para comparar. El control `--sin-memoria` sobre
  el mismo audio es lo que demuestra que cambia la decisión y no es decorativa.

**Qué decisión cambió**

D15 (el agente propone, la política dispone), D16 (la magnitud de la desviación como dato,
no como intuición) y D17 (la memoria como archivo propio con ventana, no como historial).

**Evidencia**

`EVIDENCIAS.md` · evidencias 17 a 23.

### Preguntas de razonamiento del Hito 4

> Responder con mis palabras antes de pasar al Hito 5.

1. **Explica con mi propio ejemplo la diferencia entre la memoria de mi aplicación y el
   entrenamiento del modelo.** (Está en el encabezado de `memoria.py`; hay que poder
   decirlo sin leerlo.)
   ⬅ *pendiente*
2. **¿Qué parte de mi sistema es probabilística y qué parte determinista? ¿Qué pasaría si
   invirtiera los papeles?**
   ⬅ *pendiente*
3. **En B-23 el sistema no decide. ¿Por qué eso es mejor que inmovilizar por si acaso?
   ¿Qué pasaría en producción con esa unidad?**
   ⬅ *pendiente*
4. **La política solo puede endurecer la propuesta del agente, nunca ablandarla. ¿Qué
   riesgo introduce esa asimetría?**
   ⬅ *pendiente*
5. **Si el modelo no responde, el sistema decide igual con las reglas. ¿En qué casos eso
   es suficiente y en cuáles no?**
   ⬅ *pendiente*

---

## Hito 5 · Human in the Loop y observabilidad — ✅ completado (2026-12-01)

**Qué se construyó**

- `hitl.py`: la pausa real. Cuando la decisión es `INMOVILIZAR`, el orquestador **no
  escribe nada**: deja una solicitud en `data/hitl.jsonl` con todo lo necesario para
  ejecutarla después, y termina. La decisión llega desde **otro proceso**, con el mismo
  `run_id`, posiblemente horas más tarde. Es el equivalente al checkpoint del Módulo 3.
- Las tres ramas, cada una demostrada contra la base: **aprobar** crea la orden y pasa la
  unidad a `INMOVILIZADA`; **rechazar** no escribe nada y registra quién asumió el riesgo;
  **timeout** aplica la decisión por defecto segura, `RETENIDA_PREVENTIVA`.
- `observabilidad.py`: una línea JSON por evento en `trazas/ejecuciones.jsonl`, con el
  mínimo que pide el enunciado y algo más — latencia total y por etapa (STT, visión, cada
  tool, agente), tools con sus argumentos y su resultado, errores, resultado del HITL,
  tokens, costo estimado y `run_id` en todos los eventos.
- `metricas.py`: p50/p95 por etapa, tasa de error por etapa y por tool, aciertos de caché,
  reparto de decisiones, cuántas veces la política endureció la propuesta del agente,
  discrepancias detectadas, tasa de aprobación, espera del humano y costo por ejecución.
- 19 pruebas nuevas (60 en total), con las trazas, las solicitudes y la memoria aisladas en
  una carpeta temporal para no ensuciar la evidencia real.

**Por qué el HITL está donde está**

El control ya vivía en la tool desde el Hito 3 (sin `Aprobacion` no escribe). Este hito
añade lo que faltaba: **dónde se interrumpe el flujo** y **qué pasa si nadie contesta**.
Que la aprobación llegue desde otro proceso no es un detalle de implementación: es lo que
hace que la pausa sea real y no un `input()` esperando en la misma terminal.

**Qué falló**

- Las métricas contaban **tres solicitudes pendientes** cuando las tres estaban resueltas:
  sumaba los eventos `SOLICITADA` en vez de mirar el último evento de cada `run_id`. El
  archivo es append-only, así que cada solicitud deja dos líneas o más. Corregido y con una
  prueba que lo fija (`test_el_estado_del_hitl_es_el_ultimo_evento`).

**Qué aprendí**

- Un registro append-only obliga a pensar cómo se lee: el estado no es la suma de los
  eventos, es el último de cada identificador. Gané trazabilidad del *momento* de cada
  decisión y, a cambio, toda lectura tiene que reducir por `run_id`.
- La decisión por defecto no es "no hacer nada". No responder tiene que significar algo, y
  ese algo debe proteger lo más caro: aquí, que el bus no salga.
- Las métricas tienen que decir algo que yo no sepa ya. El p95 por etapa muestra que el
  agente domina la latencia (≈27 s de ≈27 s totales) y que la caché de percepción deja las
  dos etapas de percepción en milisegundos. Lo que haría en producción es atacar esa etapa.

**Qué decisión cambió**

D18 (el timeout retiene con registro, en vez de dejar la unidad sin rastro como decía el
plan), D19 (trazas append-only con eventos unidos por `run_id`) y D20 (el timeout no cuenta
como decisión humana en la tasa de aprobación).

**Evidencia**

`EVIDENCIAS.md` · evidencias 25 a 30.

### Preguntas de razonamiento del Hito 5

> Responder con mis palabras antes de pasar al Hito 6.

1. **¿Por qué la aprobación llega desde otro proceso y no con un `input()` en la misma
   ejecución? ¿Qué se gana y qué se complica?**
   ⬅ *pendiente*
2. **Si nadie responde, ¿por qué `RETENIDA_PREVENTIVA` y no `INMOVILIZADA`? ¿Qué distingue
   una de la otra para el taller?**
   ⬅ *pendiente*
3. **Mirando las métricas: ¿qué etapa atacaría primero para que el mecánico espere menos, y
   qué riesgo tendría ese cambio?**
   ⬅ *pendiente*
4. **¿Qué diagnosticaría con estas trazas si mañana el sistema empieza a inmovilizar el
   doble de unidades?**
   ⬅ *pendiente*
5. **¿Qué información de las trazas no debería salir nunca del taller?**
   ⬅ *pendiente*

---

## Hito 6 · Robustez, informe y video — ✅ completado (2026-12-01)

**Qué se construyó**

- `pruebas_adversariales.py`: diez pruebas ejecutables contra una **copia temporal** de la
  base, cada una con entrada, resultado esperado, resultado real y análisis. 10 de 10
  pasan. Ejecutarlas no ensucia la evidencia ni deja unidades inmovilizadas.
- `docs/diagrama_arquitectura.md`: las nueve capas con las cuatro categorías marcadas, en
  Mermaid y en texto plano para el video, más las tres alternativas que descarté y por qué.
- `docs/FALLAS.md`: las siete fallas reales con síntoma, hipótesis, diagnóstico, causa
  raíz, solución, aprendizaje y evidencia. En cuatro la causa raíz resultó distinta de la
  hipótesis inicial.
- `docs/LIMITACIONES.md`: lo que el sistema no hace, encabezado por las tres más
  importantes.
- `docs/informe.md`: el informe técnico completo, con la sección de producción respondiendo
  las diez preguntas del enunciado.
- `../GUION_VIDEO.md`: guion minuto a minuto con los comandos exactos.

**Qué falló**

Nada nuevo: las diez pruebas adversariales pasaron en la primera ejecución completa. Tiene
sentido — nueve de las diez prueban comportamientos que ya habían sido corregidos en los
hitos anteriores, casi siempre a raíz de una falla real. La única que nunca había fallado
es A5 (unidad sin telemetría), porque esa distinción se diseñó desde el principio con la
lección del Módulo 3.

**Qué aprendí**

- Escribir el informe obligó a justificar decisiones que había tomado por intuición. La
  pregunta 4 de producción —*¿qué métricas faltan?*— fue la más incómoda: mido latencia,
  errores y costo, que son la salud del sistema, pero **no si acierta**. Eso no se arregla
  con código, necesita realimentación del taller.
- El riesgo que más me preocupa no es técnico. La fatiga de alertas no rompe nada: el
  sistema sigue funcionando perfecto mientras el control humano se vuelve decorativo.
- Documentar las fallas ordenadas mostró un patrón que no había visto: en cuatro de siete
  la causa raíz era distinta de mi hipótesis, y en todas las encontré probando el caso en
  el que el sistema **no** debía encontrar nada.

**Evidencia**

`EVIDENCIAS.md` · evidencias 31 y 32.

### Lo que queda, y es solo tuyo

- [ ] Responder las **preguntas de razonamiento** de los seis hitos.
- [ ] Grabar `C-33_9535_romero.mp4` siguiendo `../GUION_VIDEO.md`.
- [ ] Exportar `docs/informe.md` a `docs/informe.pdf`.
- [ ] Pegar el enlace no listado del video en el README y en el informe.
