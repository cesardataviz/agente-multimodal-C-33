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
   Percepción es lo que el sistema ve u oye del mundo: la nota de voz del mecánico, que pasa por
   STT, y la foto del componente, que pasa por el modelo de visión. Son evidencia y pueden estar
   equivocadas. Dato maestro es la ficha oficial de la unidad en la base: estado operativo,
   kilometraje, órdenes de trabajo abiertas y la ruta asignada hoy; tiene autoridad
   administrativa aunque pueda estar desactualizada. La telemetría la trato como una tercera
   categoría, evidencia instrumental: son números, pero son una **medición** de un sensor que
   puede estar descalibrado, no un registro que la empresa haya decidido y firmado. Que la
   temperatura marque 104.1 °C no es un hecho administrativo; que la orden OT-B-23-1 esté
   abierta, sí. La distinción no es filosófica: decide quién gana en un conflicto. Si la
   telemetría fuera dato maestro, una lectura normal podría cerrar una orden abierta, que es
   justo lo que el caso B-23 no debe permitir.
2. **¿Qué decisiones de este escenario no necesitan un LLM?**
   Casi todas las que cuestan dinero. No necesitan LLM: comparar una lectura contra el umbral de
   su modelo (104.1 > 98.0 es una resta), decidir que una unidad con una orden de frenos abierta
   no sale, calcular si el servicio está vencido, calcular la criticidad a partir de la
   ocupación y el perfil de la ruta, detectar que dos fuentes se contradicen y subir la
   severidad cuando la misma unidad se reporta dos veces el mismo día. Todo eso es determinista,
   auditable y repetible. El LLM hace falta para lo que un programa no sabe hacer: entender que
   "botó vapor por el radiador y dejó una mancha verdosa" describe un problema de refrigeración,
   combinar cuatro fuentes heterogéneas en una explicación y redactar el mensaje para el
   mecánico. Se ve en el código: las cinco reglas de `agente/politica.py` son comparaciones,
   ninguna llama a un modelo.
3. **Si la semilla solo cambiara los nombres de las unidades, ¿por qué el enunciado lo
   consideraría un uso cosmético? ¿Qué cambia en mi caso cuando cambia la semilla?**
   Sería cosmético porque el nombre de una unidad no entra en ninguna decisión: cambiarlo daría
   un escenario distinto en apariencia y exactamente el mismo comportamiento. En mi caso la
   semilla 9535 mueve cuatro elementos y los cuatro entran en una regla: las lecturas de
   telemetría y los umbrales por modelo deciden qué unidades tienen alerta y de qué magnitud;
   los kilómetros desde el último servicio y las órdenes abiertas deciden si se activan R4 y R1;
   y los pasajeros programados deciden la criticidad, es decir cuánto cuesta equivocarse. Con
   otra semilla, otras unidades serían el caso base y el de contradicción. De hecho me pasó al
   revés: el escenario que salió me obligó a cambiar el caso de memoria de B-18 a B-11, porque
   B-18 tiene una orden de frenos abierta y la regla dura lo inmoviliza desde el primer reporte.
4. **¿Cuál es el costo del error en cada dirección: inmovilizar un bus que estaba bien, o
   dejar salir uno que estaba mal? ¿Cuál de los dos debe proteger el valor por defecto?**
   Inmovilizar un bus que estaba bien cuesta dinero y reputación: hay que reprogramar pasajeros
   que ya compraron pasaje, cubrir la ruta con otra unidad o devolver el dinero, y el taller
   pierde horas revisando algo sano. Es un costo alto, medible y recuperable. Dejar salir un bus
   que estaba mal cuesta una avería en carretera y, en el peor caso, un accidente: en rutas de
   sierra alta como la R-06 un rescate tarda horas. Es menos frecuente y no se recupera. Por eso
   el valor por defecto protege la segunda dirección: si nadie responde a la solicitud de
   aprobación dentro del plazo, la unidad **no sale** y queda en `RETENIDA_PREVENTIVA`. No
   contestar no puede significar que el bus salga. El riesgo del otro extremo está anotado como
   limitación L1: el sistema inmoviliza de más.
5. **La regla de criticidad da ALTA a un bus casi vacío en ruta de sierra y MEDIA a uno casi
   lleno en la costa (B-14, 38/48 pasajeros). ¿Es eso lo que quiero? ¿Cambiarías la regla?**
   Sí, y es deliberado, aunque al principio me chocó. La criticidad no mide cuánta gente va a
   bordo, mide **cuánto cuesta equivocarse con esa unidad hoy**, y en eso pesa más dónde va que
   cuántos van: una falla de motor en la R-06, Huancayo-Ayacucho, con nueve pasajeros, deja a
   esas nueve personas varadas en altura con un rescate a horas de distancia; la misma falla en
   la R-05, Lima-Ica, con 38 pasajeros, se resuelve con otra unidad en una carretera transitada.
   Dicho eso, la regla tiene un borde discutible: B-14 queda en 0.79 de ocupación, justo por
   debajo del 0.80 que subiría la criticidad, así que un pasajero más cambiaría la
   clasificación. Con datos reales de rescates y cancelaciones reemplazaría el umbral por un
   costo estimado en soles.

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
   Gano tres cosas. Puedo **registrar y revisar** qué entendió el sistema: la transcripción
   queda en la traza, y si una decisión sale mal puedo ver si el problema fue el reporte, la
   transcripción o el razonamiento. Puedo **medir esa etapa por separado**, que es lo que me
   permite decir que el STT tarda unos tres segundos y el agente veintisiete. Y, sobre todo,
   puedo **calcular una confianza**: `whisper-1` devuelve `avg_logprob` y `no_speech_prob` por
   segmento, y sin esas señales no habría detectado que el modelo inventaba texto a partir del
   ruido del taller. Pierdo el tono y la urgencia de la voz: un mecánico alarmado y uno
   tranquilo producen el mismo texto. Y pierdo una etapa de latencia. Transcribo antes porque
   necesito poder desconfiar de lo que oí.
2. **La confianza de la transcripción sale de `avg_logprob` y `no_speech_prob`. ¿Qué mide
   realmente ese número y qué NO mide?**
   `avg_logprob` es el logaritmo de la probabilidad media que el modelo asignó a los tokens que
   eligió; al pasarlo por `exp()` queda entre 0 y 1 y dice cuán seguro estaba el modelo de lo
   que escribió. `no_speech_prob` dice cuánto cree el modelo que en ese segmento no hay voz. Mi
   confianza es el producto de la primera por el complemento de la segunda. Eso mide la
   **seguridad interna del modelo al transcribir**. Lo que NO mide es si la transcripción es
   correcta: puede estar muy seguro y equivocarse, y de hecho en la nota del caso base
   transcribe "voto vapor" en vez de "botó vapor" con una confianza de 0.769. Tampoco mide si lo
   que dijo el mecánico es cierto ni si describe bien la falla. No es una probabilidad calibrada
   de acierto, es una señal para decidir si vale la pena confiar en el texto.
3. **Si la foto dice `SIN_HALLAZGO` y la telemetría marca sobrecalentamiento, ¿cuál de las
   dos tiene razón? ¿Qué debería hacer el sistema?**
   Para el estado interno del motor manda la telemetría, porque la cámara solo ve el exterior:
   un motor puede estar sobrecalentándose sin que se vea nada por fuera. Pero "manda" no
   significa que el sistema actúe como si la foto no existiera. Lo que hace es registrar la
   discrepancia `TELEMETRIA_VS_IMAGEN`, bajar la confianza y escalar, porque la contradicción
   misma es información: puede ser un sensor descalibrado, una falla interna que la foto no
   alcanza a mostrar, o que el mecánico fotografió la zona equivocada. Las tres requieren que
   alguien vaya a mirar. Lo que no se hace nunca es elegir una fuente en silencio y seguir. Está
   implementado como regla en `agente/politica.py`, no como opinión del modelo, porque un LLM
   tiende a explicar la contradicción en vez de señalarla.
4. **¿Por qué la versión del prompt entra en la clave de la caché?**
   Porque la caché guarda el **resultado** de mirar una imagen, y ese resultado depende de tres
   cosas: la imagen, el modelo y el prompt. La clave es el hash del contenido del archivo más el
   nombre del modelo más la versión del prompt. Si cambio el prompt y no cambio la clave, el
   sistema seguiría devolviendo las lecturas viejas y yo creería que la corrección no funcionó —
   me habría pasado exactamente eso al pasar de `vision-v1` a `vision-v2`, porque las tres
   imágenes ya estaban cacheadas con el resultado equivocado. Un prompt es código: cambiarlo
   cambia el comportamiento, así que tiene que invalidar lo guardado igual que cambiar de
   modelo. El hash es del contenido y no del nombre, así que renombrar la foto reutiliza el
   resultado y editarla lo recalcula.
5. **El sistema sigue funcionando con una sola fuente, pero con menos confianza. ¿Dónde
   pondría el límite para decir "con esto no decido"?**
   El límite no está en el número de fuentes sino en qué decisión se quiere tomar con ellas, y
   vive en un solo sitio: `UMBRAL_CONFIANZA_LIBERAR = 0.45`. Por debajo de esa confianza el
   sistema **no libera** una unidad, pasa a `NO_DECIDIR`. En cambio sí puede inmovilizar con
   confianza baja, porque las reglas duras no dependen de la confianza del modelo: una orden de
   frenos abierta es un hecho administrativo. La asimetría es deliberada: hace falta estar
   bastante seguro para dejar salir un bus y no hace falta estarlo para pararlo. Con una sola
   fuente de percepción la confianza del paquete se castiga un 30 %, así que una fuente sola
   rara vez alcanza para liberar. Se comprueba con B-07: con las cuatro fuentes decide
   `LIBERAR`; sin la foto, se vuelve prudente.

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
   Porque la tool es el último punto antes de que algo pase en el mundo real. Si la comprobación
   estuviera en la interfaz, bastaría con llamar a la función desde otro sitio —un script, una
   prueba, un agente futuro, yo mismo dentro de seis meses— para saltársela sin darse cuenta, y
   nada fallaría: la orden se crearía igual. Poniéndola en la firma de
   `registrar_orden_trabajo()`, no existe ningún camino al efecto que no pase por una
   `Aprobacion`. Además obliga a que el Human in the Loop sea real, porque el agente no puede
   llamar a la tool por su cuenta: alguien tiene que entregarle una aprobación que viene de
   fuera. La prueba adversarial A6 es exactamente ese ataque —llamar a la tool directamente,
   saltándose la interfaz— y devuelve `FALTA_APROBACION` sin tocar la base.
2. **¿Qué pasaría sin la idempotencia por `run_id` si el flujo se reanuda después de la
   pausa del Hito 5?**
   El flujo se pausa esperando al jefe de taller y se reanuda después, desde otro proceso. Sin
   idempotencia, cada reintento crearía una orden nueva para el mismo hecho: dos órdenes por la
   misma fuga, el taller trabajando dos veces sobre lo mismo y el estado de la unidad escrito
   dos veces. Peor todavía si el reintento es automático por un error de red, porque nadie se
   enteraría. Con la comprobación por `run_id`, la segunda llamada devuelve `ya_existia=True` y
   no escribe nada. Lo construí en el Hito 3, antes de que existiera la pausa que lo hace
   necesario, porque en el proyecto del Módulo 3 me encontré justo con ese problema: un efecto
   secundario antes de un `interrupt()` que se ejecutaba de nuevo al reanudar.
3. **¿Por qué no expondría una tool `ejecutar_sql(consulta)` aunque fuera más flexible?**
   Porque la consulta la escribiría un modelo probabilístico y yo perdería el control de tres
   cosas. El **alcance**: una consulta libre puede leer toda la base, incluidas tablas que el
   agente no necesita. La **integridad**: por ese camino podría colarse un `UPDATE` o un
   `DELETE`, y por eso mis tools de consulta abren SQLite en modo solo lectura, para que eso sea
   imposible a nivel de motor. Y la **previsibilidad**: una consulta mal formada puede bloquear
   o sobrecargar la base, y no se pueden escribir pruebas sobre un conjunto infinito de
   consultas posibles. Con tools específicas, el agente elige **qué** preguntar y nunca
   **cómo**: el repertorio es finito, conocido y auditable. El precio es que cada pregunta nueva
   exige una tool nueva, y lo acepto.
4. **`SIN_TELEMETRIA` en una unidad que sí existe: ¿es un error del sistema o información
   del negocio? ¿Qué debería hacer el agente con eso?**
   Información del negocio, y de las importantes. Que una unidad exista en el catálogo pero no
   reporte lecturas significa que su sensor está caído, que la unidad lleva tiempo sin
   encenderse o que se acaba de incorporar a la flota. Ninguna de las tres es un fallo de mi
   programa y las tres requieren que alguien haga algo. Por eso es un código distinto de
   `UNIDAD_NO_EXISTE`: confundirlos haría que el sistema tratara una unidad real y ciega como si
   no existiera. Lo que debe hacer el agente es seguir decidiendo con las fuentes que sí tiene
   —el reporte, la foto y la ficha—, declarar que la telemetría no está disponible y bajar su
   confianza. Lo que no debe hacer es interpretar el silencio del sensor como "todo en orden".
   La prueba adversarial A5 lo verifica.
5. **La comparación contra los umbrales se hace en Python y no se le pregunta al modelo.
   ¿Qué más de mi sistema debería seguir esa misma regla?**
   Todo lo que sea objetivo y tenga consecuencia. Ya la siguen la comparación contra umbrales y
   su magnitud, la regla de que una orden de frenos abierta inmoviliza, el cálculo de servicio
   vencido, la criticidad de la ruta, la detección de contradicciones y el escalamiento por
   reincidencia. Si el sistema creciera, le aplicaría la misma regla a cualquier cosa que tenga
   que ver con plata o con seguridad: una reserva de repuestos, el costo estimado de una
   cancelación, los permisos de quién puede aprobar qué. El criterio es sencillo: si la
   respuesta se puede calcular y tiene que dar lo mismo todas las veces, no es trabajo de un
   modelo. Al LLM le dejo lo que requiere interpretar lenguaje o imágenes y explicarlo. Eso sí,
   el modelo **ve** las alertas ya calculadas; lo que no hace es calcularlas.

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
   La memoria es lo que **mi aplicación** guarda en `data/memoria.jsonl` y vuelve a pegar en el
   prompt la próxima vez. La controlo yo: puedo leerla, editarla, borrarla o cambiar la ventana
   de 24 horas. El entrenamiento son los pesos del modelo, que fijó el proveedor antes de que yo
   existiera, y nada de lo que el agente "recuerda" los toca. Mi ejemplo es la unidad B-11: a
   las 06:12 el mecánico reporta que suena ronca y el sistema concluye `PROGRAMAR`; a las 14:40
   la vuelve a reportar y el sistema concluye `INMOVILIZAR`. El agente recuerda el primer
   reporte únicamente porque esa línea de JSONL se vuelve a leer y se inyecta en el prompt: si
   borro el archivo, el segundo reporte vuelve a dar `PROGRAMAR`, y lo demuestro con `--sin-
   memoria`. El modelo es exactamente el mismo en las dos llamadas: no aprendió nada de la B-11
   entre una y otra.
2. **¿Qué parte de mi sistema es probabilística y qué parte determinista? ¿Qué pasaría si
   invirtiera los papeles?**
   Probabilístico: el STT, el modelo de visión y el agente que combina las fuentes y propone una
   acción. Determinista: la generación del escenario desde la semilla, las tres tools, las cinco
   reglas de la política, los detectores de contradicción, la clasificación de la magnitud de
   las alertas, la memoria y la observabilidad. Dicho de otra forma: lo probabilístico
   interpreta, lo determinista decide. Si invirtiera los papeles —que el modelo decidiera y el
   código solo diera formato— perdería la capacidad de explicar por qué se paró un bus, las
   decisiones dejarían de ser repetibles con la misma entrada, no podría escribir pruebas sobre
   ellas, y una alucinación podría dejar salir una unidad con una orden de frenos abierta. Al
   revés, si todo fuera determinista, el sistema no podría leer un reporte hablado y no haría
   falta un agente. El dato que lo respalda: con un modelo inexistente forzado, el sistema
   siguió decidiendo `INMOVILIZAR` por regla.
3. **En B-23 el sistema no decide. ¿Por qué eso es mejor que inmovilizar por si acaso?
   ¿Qué pasaría en producción con esa unidad?**
   Porque inmovilizar por si acaso resolvería la contradicción en silencio y a ciegas. En B-23
   el mecánico dice que la unidad está lista, la foto no ve nada y la telemetría está en rango,
   pero hay una orden de sobrecalentamiento abierta de ayer. Hay dos explicaciones posibles y
   opuestas: o la unidad sigue fallando y la percepción no lo capta, o la reparación se hizo y
   la orden quedó abierta por un error administrativo. Inmovilizar elegiría la primera sin
   evidencia y nadie investigaría la segunda, así que el error administrativo se repetiría
   mañana. `NO_DECIDIR` deja constancia de que algo no cuadra y manda a una persona a mirarlo.
   En producción saldría como una tarea con nombre propio para el supervisor de operaciones:
   verificar si la orden OT-B-23-1 debió cerrarse. Mientras tanto la unidad no se libera, porque
   la orden sigue abierta: no decidir no es lo mismo que no hacer nada.
4. **La política solo puede endurecer la propuesta del agente, nunca ablandarla. ¿Qué
   riesgo introduce esa asimetría?**
   Que el sistema se equivoque siempre hacia el mismo lado: inmovilizar de más. Si el agente
   propone algo duro sin buen fundamento, nada lo corrige hacia abajo; las reglas solo pueden
   subir. Sumado a que el modelo ya tiende a la acción dura —con las instrucciones v1 proponía
   inmovilizar en cinco de siete casos—, el resultado natural es un sistema que para más buses
   de los necesarios. El riesgo concreto no es técnico sino humano: **fatiga de alertas**. Un
   jefe de taller que recibe demasiadas solicitudes empieza a aprobar sin leer, y el control se
   vuelve decorativo sin que nada falle aparentemente. Hoy lo contiene que la acción exige
   aprobación y que el humano ve los motivos concretos. Lo detectaría mirando la tasa de
   aprobación cerca del 100 % junto con tiempos de respuesta cada vez más cortos.
5. **Si el modelo no responde, el sistema decide igual con las reglas. ¿En qué casos eso
   es suficiente y en cuáles no?**
   Alcanza cuando la decisión depende de hechos que ya están en la base o en los sensores: una
   orden de frenos abierta, un servicio vencido, una lectura muy por encima del umbral, una
   reincidencia del mismo día. En esos casos el sistema inmoviliza o programa con el mismo
   fundamento que tendría con el agente vivo, y así ocurrió al forzar un modelo inexistente
   sobre B-09: decidió `INMOVILIZAR` por la regla R1. No alcanza cuando lo decisivo está en el
   reporte del mecánico o en la foto, porque sin agente nadie interpreta esas dos fuentes: un
   reporte de humo o de olor a quemado que ninguna regla cubre se perdería, y una unidad sin
   alertas ni órdenes abiertas quedaría sin análisis. Por eso en modo degradado la confianza cae
   mucho —a 0.2 en ese caso— y queda visible en la traza. Un agente caído degrada el sistema, no
   lo apaga; lo que se pierde es justamente la parte multimodal.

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
   Porque un `input()` obliga a que el jefe de taller esté sentado frente a la misma terminal en
   el mismo momento, y así no trabaja un taller: el mecánico reporta a las seis de la mañana en
   el patio y el jefe puede responder veinte minutos después desde su oficina. Con `input()` el
   proceso quedaría bloqueado, y si se cae o se cierra la terminal se pierde la solicitud. Como
   está, la ejecución **termina** dejando la solicitud en disco con todo lo necesario para
   ejecutarla más tarde —unidad, tipo de falla, severidad, motivos, ruta, pasajeros y
   vencimiento— y otro proceso la retoma por su `run_id`. Lo que se complica: hay que persistir
   el estado, resolver qué pasa si nadie responde y garantizar que retomar dos veces no duplique
   el efecto. Las tres cosas están resueltas y las tres harían falta en producción de todos
   modos.
2. **Si nadie responde, ¿por qué `RETENIDA_PREVENTIVA` y no `INMOVILIZADA`? ¿Qué distingue
   una de la otra para el taller?**
   Porque no son la misma situación y el taller necesita distinguirlas. `INMOVILIZADA` significa
   que una persona miró el caso y decidió que el bus no sale; `RETENIDA_PREVENTIVA` significa
   que nadie contestó y el sistema aplicó el valor por defecto. Para el turno siguiente la
   diferencia es toda: la primera ya tiene un diagnóstico asumido y la segunda está esperando
   que alguien la mire. Si usara el mismo estado para ambas, al rato nadie sabría qué unidades
   fueron evaluadas de verdad. En las dos el bus se queda, porque no responder no puede
   significar que salga, y en las dos queda una orden registrada: sin registro nada impediría
   que la unidad saliera y nadie sabría por qué está parada. Lo que cambia es quién aparece como
   responsable: en el timeout, `politica_por_defecto`.
3. **Mirando las métricas: ¿qué etapa atacaría primero para que el mecánico espere menos, y
   qué riesgo tendría ese cambio?**
   El agente, sin dudarlo: se lleva prácticamente toda la latencia, unos 27 segundos de los 27
   totales, porque la percepción viene de caché en milisegundos y las tools responden en menos
   de un milisegundo contra SQLite. Hay tres caminos y cada uno tiene su costo. Un modelo más
   pequeño y rápido: riesgo de perder calidad en la fusión de fuentes, que es justo lo que más
   me costó afinar entre la v1 y la v2 de las instrucciones. Acortar el contexto: riesgo de
   quitarle información que necesita, y ya aprendí que cuando le falta un dato razona peor.
   Responder primero con la decisión de las reglas y completar la explicación después: no reduce
   el tiempo total, pero el mecánico deja de esperar, a cambio de una interfaz más compleja.
   Probaría el tercero primero, porque es el único que no toca la calidad de la decisión.
4. **¿Qué diagnosticaría con estas trazas si mañana el sistema empieza a inmovilizar el
   doble de unidades?**
   Lo primero sería comparar el reparto de decisiones contra las propuestas del agente, que
   están las dos en la misma traza, junto con el contador de veces que la política endureció la
   propuesta. Si el aumento viene de la política, cambió el escenario: habría que ver si
   subieron las alertas de telemetría —y entonces revisar si es la flota o son los sensores— o
   si hay más órdenes abiertas sin cerrar, que fue el caso de B-23. Si viene del agente, cambió
   él: miraría la versión de instrucciones que registra cada traza, por si alguien la cambió, y
   las discrepancias detectadas. También compararía la confianza media: si las decisiones duras
   vienen con confianza baja, el sistema está escalando por miedo y no por evidencia. Y cruzaría
   con el HITL: si el jefe de taller empezó a rechazar más, el sistema se volvió desconfiado y
   él no está de acuerdo. Esa tasa de rechazo es hoy la única señal que tengo sobre si el
   sistema acierta.
5. **¿Qué información de las trazas no debería salir nunca del taller?**
   Hoy las trazas guardan la transcripción de la nota de voz, y ahí está el punto delicado: es
   la voz de un trabajador identificable hablando de su trabajo. El texto en sí es información
   operativa sobre un bus y me hace falta para diagnosticar una decisión equivocada, pero no
   debería salir del taller asociado a quién lo dijo ni usarse para evaluar el desempeño de
   nadie. Tampoco deberían salir los nombres de quienes aprueban o rechazan, que hoy quedan en
   claro en cada evento de HITL, ni las fotos originales, que en un patio real pueden traer
   caras y placas: antes de enviarlas a un proveedor haría falta un paso de difuminado. Lo que
   sí puede salir sin problema son las latencias, los códigos de error, las magnitudes de las
   alertas y las decisiones: es lo que necesito para operar y no identifica a nadie.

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

- [x] Responder las **preguntas de razonamiento** de los seis hitos (25, respondidas en este archivo).
- [ ] Grabar `C-33_9535_romero.mp4` siguiendo `../GUION_VIDEO.md`.
- [ ] Exportar `docs/informe.md` a `docs/informe.pdf`.
- [ ] Pegar el enlace no listado del video en el README y en el informe.
