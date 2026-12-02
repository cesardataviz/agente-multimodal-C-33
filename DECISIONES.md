# Diario de decisiones · C-33 · semilla 9535

El enunciado pide mínimo cinco decisiones con **problema · alternativas · decisión ·
justificación · riesgo**. Se van agregando a medida que se construye; no se escriben al final.

---

## D1 · Catálogo en CSV, estado por semilla, base reconstruida a mano

- **Problema:** ¿qué parte del escenario es fija y qué parte la genera la semilla?
- **Alternativas:** (a) todo en CSV fijo, la semilla solo para detalles cosméticos; (b) todo generado por la semilla, incluido el catálogo; (c) catálogo fijo en CSV + estado generado.
- **Decisión:** (c). `data/catalogo/*.csv` tiene lo estable del negocio (modelos, unidades, rutas, tipos de falla) y `escenario.py` genera el estado (telemetría, umbrales, mantenimiento, asignaciones). `cargar_datos.py` se ejecuta **explícitamente**, no al arrancar el agente.
- **Justificación:** la opción (a) haría cosmético el uso de la semilla, que el enunciado rechaza. La (b) obligaría a inventar nombres y modelos aleatorios, que no aportan nada. Y reconstruir la base en cada ejecución borraría las órdenes de trabajo que crea el agente, que son justamente la evidencia del efecto persistente.
- **Riesgo:** si edito un CSV y olvido ejecutar `cargar_datos.py`, el agente lee datos viejos sin avisar. Mitigación pendiente (Hito 3): comparar un hash del catálogo con el guardado en la base.

## D2 · Un solo generador aleatorio con orden fijo, blindado por prueba

- **Problema:** con un único `random.Random(9535)`, insertar o reordenar una llamada corre toda la secuencia y cambia valores ya documentados. En el Módulo 3 me pasó y quedó commiteado.
- **Alternativas:** (a) un generador por elemento (`random.Random(semilla + 1)`, `+ 2`, …), inmune al reordenamiento; (b) un único generador con el orden documentado; (c) un único generador más una prueba que fije los valores esperados.
- **Decisión:** (c). Un solo `rng` en el orden telemetría → umbrales → mantenimiento → asignaciones, documentado en la cabecera de `escenario.py`, y `smoke_test.py` comprueba cinco valores concretos del escenario.
- **Justificación:** (a) es técnicamente más robusto, pero reparte la semilla en cuatro semillas derivadas y hace más difícil explicar en el video "dónde entra la semilla": el enunciado pide señalar ese punto con claridad. Con (c) el punto de entrada sigue siendo uno y el riesgo queda cubierto por una prueba que falla en el acto.
- **Riesgo:** cualquier elemento nuevo debe ir **al final** de la secuencia; si va en medio, el escenario cambia y hay que actualizar la documentación y los valores de la prueba. El riesgo está asumido a cambio de un punto de entrada único.

## D3 · "Hoy" fijo: lunes 2026-11-30

- **Problema:** las órdenes abiertas, las asignaciones y los días transcurridos se calculan contra una fecha. Con `date.today()` el escenario cambia solo.
- **Alternativas:** (a) fecha del sistema; (b) fecha fija en `config_caso.py`.
- **Decisión:** (b), `FECHA_REFERENCIA = 2026-11-30` (lunes laborable).
- **Justificación:** el video y las evidencias tienen que poder repetirse exactamente; con la fecha del sistema, una orden "de ayer" pasaría a ser "de hace tres semanas" y la prueba de contradicción perdería sentido.
- **Riesgo:** el escenario queda congelado y hay que explicarlo; si alguien espera `date.today()`, el sistema parece desactualizado. Se declara en el README y se imprime en cada ejecución.

## D4 · Umbrales de alerta por modelo de bus, no por flota

- **Problema:** ¿un solo umbral para toda la flota o uno por modelo?
- **Alternativas:** (a) umbral único; (b) umbral por modelo (elemento 2 de la semilla); (c) umbral por unidad.
- **Decisión:** (b).
- **Justificación:** un Hino de 4 cilindros y un Scania de 6 no toleran la misma temperatura; además hace que la semilla modifique un elemento con consecuencia real en la decisión, no un número decorativo. Por unidad (c) sería irreal: los límites los fija el fabricante del modelo.
- **Riesgo:** la semilla le dio al Scania el umbral de presión más estricto (2.20 bar), así que **las tres unidades Scania marcan presión baja a la vez**. Un sistema ingenuo inmovilizaría tres buses. Lo convertí en caso de prueba (reporte 6 de `docs/clasificacion_reportes.md`): un patrón que afecta a todo un modelo apunta al umbral o al sensor, no a tres motores fallando el mismo día.

## D5 · Unidad con orden crítica abierta queda EN_OBSERVACION, no inmovilizada

- **Problema:** la semilla dejó dos unidades (B-09 y B-18) con una orden de **frenos** abierta, y el catálogo marca frenos como `inmoviliza_siempre`. ¿Con qué estado entran al día?
- **Alternativas:** (a) inmovilizarlas en la carga de datos; (b) ignorar las órdenes al fijar el estado; (c) un estado intermedio `EN_OBSERVACION`.
- **Decisión:** (c), y se documenta la regla en `estado_operativo_inicial()`.
- **Justificación:** (a) haría trivial el caso B-09 —el agente no tendría nada que decidir— y además es falso: en un taller real una unidad circula con órdenes abiertas pendientes de inspección. (b) esconde el problema. Con (c) el dato maestro muestra una tensión real (una unidad con orden de frenos abierta **y** ruta asignada con pasajeros) que el agente debe reportar, no disimular.
- **Riesgo:** el estado inicial puede leerse como una inconsistencia del escenario. Es deliberada y está documentada aquí y en `docs/clasificacion_reportes.md`.

## D6 · Salida de consola solo en ASCII

- **Problema:** la cabecera de cada ejecución usaba `·` y la consola de Windows (cp1252) la imprimía como `�`. Las mismas líneas se leen en el video y se escriben en las trazas.
- **Alternativas:** (a) forzar UTF-8 en la consola desde el código; (b) usar solo ASCII en lo que se imprime.
- **Decisión:** (b) para la salida; el código y los `.md` siguen en UTF-8.
- **Justificación:** depender de la codificación de la consola del evaluador es un riesgo innecesario — el enunciado exige que funcione en otra máquina.
- **Riesgo:** los mensajes quedan sin tildes. Es un costo aceptable en logs; la documentación sí las lleva.

## D7 · `whisper-1` para transcribir, pudiendo usar modelos más nuevos

- **Problema:** la cuenta tiene modelos de transcripción más recientes (`gpt-4o-transcribe`, `gpt-transcribe`), presumiblemente con menos errores. ¿Cuál uso?
- **Alternativas:** (a) el modelo más nuevo; (b) `whisper-1`; (c) el nuevo con una confianza inventada por mí.
- **Decisión:** (b) `whisper-1`.
- **Justificación:** es el único que devuelve `verbose_json` con `avg_logprob` y `no_speech_prob` **por segmento**. Con eso la confianza es una señal del propio modelo y no un número que yo invente, y además es lo que permitió detectar la alucinación con ruido (D10). Un sistema que no sabe cuándo desconfiar de sí mismo no sirve para decidir si un bus sale a ruta.
- **Riesgo:** acepto una transcripción algo peor. Se nota: en la nota de voz del caso base transcribe "voto vapor" en vez de "botó vapor". No afecta la decisión porque el agente no depende de una palabra exacta, pero queda documentado como limitación.

## D8 · Calibración de la medida de calidad de imagen

- **Problema:** la primera fórmula (0.7 nitidez + 0.3 contraste) le dio **0.443** a una foto completamente desenfocada, casi lo mismo que a una foto nítida.
- **Alternativas:** (a) subir el umbral mínimo; (b) cambiar la fórmula; (c) quitar la medida y confiar en que el modelo diga si la foto es legible.
- **Decisión:** (b), `nitidez * (0.6 + 0.4 * contraste)`, con umbral 0.25.
- **Justificación:** el problema no era el umbral sino la suma: el contraste entre el bus oscuro y el piso claro compensaba la falta de nitidez y ponía un piso de 0.3 a cualquier imagen. Ahora la nitidez manda y el contraste solo modula. La opción (c) quedó descartada por D9: la autoevaluación del modelo no es fiable.
- **Riesgo:** sigue siendo una heurística calibrada sobre cuatro imágenes de prueba. Con fotos reales de celular habrá que recalibrarla; los valores medidos están documentados en el código para poder repetir el ejercicio.

## D9 · Prompt de visión versionado, y reescrito tras medir un falso positivo

- **Problema:** con el prompt v1, la visión clasificó `FUGA_ACEITE` con confianza 0.65–0.75 en tres imágenes, **dos de ellas sin ninguna fuga** (un motor limpio y seco, y un charco incoloro).
- **Alternativas:** (a) subir el umbral de confianza aceptable; (b) cambiar de modelo; (c) reescribir el prompt y ampliar el catálogo de categorías.
- **Decisión:** (c), prompt `vision-v2`: describir la escena antes de clasificar, citar evidencia concreta (color, brillo, extensión, punto de goteo) para afirmar una fuga, declarar las alternativas descartadas, y nueva categoría `FLUIDO_NO_IDENTIFICADO`.
- **Justificación:** (a) no servía porque la confianza era igual de alta cuando acertaba y cuando inventaba; el problema no era el umbral sino el sesgo. (b) habría costado más sin atacar la causa: el prompt pedía buscar fallas y enumeraba fugas, y `SIN_HALLAZGO` era una opción perdida en una lista dominada por fallas. Tras el cambio: motor limpio `SIN_HALLAZGO`, charco incoloro `FLUIDO_NO_IDENTIFICADO`, fuga real sigue detectada con 0.86.
- **Riesgo:** un prompt más estricto puede volver al modelo demasiado conservador y hacerle pasar por alto una fuga pequeña o mal iluminada (falso negativo). En este sistema es el error menos malo, porque la telemetría y el dato maestro siguen pudiendo levantar la alerta, pero hay que vigilarlo con casos de fugas leves.

## D10 · Una transcripción se rechaza por `no_speech_prob`, no por estar vacía

- **Problema:** con un audio de ruido de taller sin voz, Whisper **no** devuelve texto vacío: alucina una frase plausible. Mi filtro comprobaba `texto == ""` y la dejaba pasar como evidencia válida.
- **Alternativas:** (a) lista negra de frases típicas de alucinación; (b) umbral sobre `no_speech_prob` y sobre la confianza calculada; (c) pedirle al agente que juzgue si el texto tiene sentido.
- **Decisión:** (b), con `no_speech_prob >= 0.60` o confianza < 0.30 → `SIN_HABLA_DETECTADA` / `CONFIANZA_INSUFICIENTE`. El texto se conserva en la traza pero deja de ser evidencia.
- **Justificación:** la lista negra (a) es frágil y no generaliza. La (c) le pide a un LLM que detecte el problema de otro LLM, sin ninguna señal nueva. El umbral usa una señal medida: 0.808 en el ruido contra menos de 0.01 en las notas reales, un margen muy amplio.
- **Riesgo:** una nota de voz grabada en un patio muy ruidoso podría superar el umbral y descartarse siendo válida. La consecuencia es degradación, no un error de decisión: el sistema sigue con las otras fuentes y lo declara.

## D11 · La caché no puede mentir en la latencia

- **Problema:** al devolver un resultado guardado, el sistema informaba la latencia de la llamada original (14 961 ms) junto a la etiqueta "desde caché". Las métricas por etapa habrían quedado infladas y el p95 del Hito 5 no significaría nada.
- **Alternativas:** (a) no registrar latencia en los aciertos de caché; (b) informar la latencia real de leer la caché y guardar la original aparte.
- **Decisión:** (b): `latencia_ms` es el costo real (3 ms) y `latencia_original_ms` conserva el de la llamada.
- **Justificación:** las dos cifras significan cosas distintas y las dos hacen falta: una mide lo que tarda el sistema hoy, la otra lo que costaría sin caché. Borrar una deja huecos en las métricas.
- **Riesgo:** hay que recordar que el p95 de una etapa mezcla aciertos y fallos de caché. Al agregar métricas (Hito 5) habrá que separarlos.

## D12 · El control humano vive en la tool, no en la interfaz

- **Problema:** ¿dónde se comprueba que una acción irreversible fue aprobada? La rúbrica penaliza explícitamente "un confirmar decorativo que no detiene la acción".
- **Alternativas:** (a) preguntar en la interfaz y llamar a la tool si el usuario acepta; (b) que el orquestador compruebe la aprobación antes de llamar; (c) que la propia tool exija un objeto `Aprobacion` y se niegue a escribir sin él.
- **Decisión:** (c). `registrar_orden_trabajo()` recibe `aprobacion: Aprobacion | None` y devuelve `FALTA_APROBACION` sin tocar la base si no la trae.
- **Justificación:** la tool es el último punto antes del efecto. Con (a) o (b), cualquier otro camino al código —una prueba, un script, un agente futuro, yo mismo dentro de seis meses— puede saltarse el control sin darse cuenta. Además obliga a que el HITL del Hito 5 sea real: no existe forma de escribir que no pase por ahí.
- **Riesgo:** la firma de la tool se vuelve menos cómoda y el agente no puede llamarla solo; hay que pasarle una aprobación que viene de fuera. Es exactamente la incomodidad que se busca.

## D13 · Las tools de consulta abren la base en modo solo lectura

- **Problema:** nada impedía que una tool de consulta escribiera por error, y el agente podría pedir datos de formas no previstas.
- **Alternativas:** (a) confiar en que las consultas solo tengan `SELECT`; (b) abrir la base en modo `ro` por URI; (c) exponer una tool genérica `ejecutar_sql(consulta)` y dejar que el agente arme la consulta.
- **Decisión:** (b), y (c) descartada por completo.
- **Justificación:** (a) es una promesa, (b) es una garantía del motor: `sqlite3.connect("file:...?mode=ro", uri=True)` hace que cualquier escritura por ese camino falle. (c) permitiría consultas libres generadas por un modelo probabilístico, capaces de sobrecargar la base, exponer todo o modificarla; el agente elige **qué** preguntar, nunca **cómo**.
- **Riesgo:** cada pregunta nueva exige una tool nueva o ampliar una existente; el sistema es menos flexible. A cambio, el conjunto de consultas posibles es finito, conocido y auditable.

## D14 · Idempotencia por `run_id` en la acción

- **Problema:** en el Hito 5 el flujo se va a pausar esperando al jefe de taller y a reanudarse después. Si al reanudar se vuelve a ejecutar el paso, se crearían dos órdenes para el mismo hecho y la unidad se inmovilizaría dos veces.
- **Alternativas:** (a) resolverlo más adelante, cuando exista la pausa; (b) una restricción `UNIQUE` en la base; (c) comprobar el `run_id` dentro de la tool y devolver `ya_existia=True`.
- **Decisión:** (c), con la columna `run_id` ya prevista desde el Hito 1.
- **Justificación:** (a) es la trampa del Módulo 3, donde el efecto secundario antes de la pausa se descubrió tarde. (b) protegería la base pero haría que la tool devolviera una excepción fea en vez de un resultado interpretable. Con (c) la repetición es un resultado legítimo que el agente y la traza pueden leer.
- **Riesgo:** dos reportes **distintos** sobre la misma unidad en la misma ejecución quedarían fusionados en una sola orden. Hoy no puede pasar porque cada ejecución atiende un reporte, pero si el sistema llegara a procesar lotes habría que incluir el reporte en la clave.

## D15 · El agente propone, la política dispone

- **Problema:** ¿quién decide si un bus sale a ruta? Si decide el modelo, la decisión es probabilística e irrepetible; si decide solo el código, no hace falta un agente.
- **Alternativas:** (a) el modelo decide y el código solo valida el formato; (b) el código decide todo y el modelo únicamente redacta; (c) el modelo propone y una política determinista calcula la decisión final, pudiendo solo endurecerla.
- **Decisión:** (c). `PropuestaAgente` y `DecisionFinal` son objetos distintos, y `politica.decidir()` deja escrito cada motivo.
- **Justificación:** al modelo se le pide lo que un programa no sabe hacer —entender el reporte hablado, combinar evidencia heterogénea, explicar— y nunca lo que cuesta dinero o seguridad. Que la política solo endurezca asegura que ninguna alucinación del modelo deje salir una unidad que las reglas retienen. Con (a) el jefe de taller no podría auditar nada; con (b) el sistema no serviría para un reporte en lenguaje natural.
- **Riesgo:** la asimetría introduce un sesgo hacia inmovilizar de más, y el sistema puede escalar en exceso. Está contenido porque la acción exige aprobación humana y porque el jefe de taller ve los motivos concretos; pero si el volumen creciera, la fatiga de alertas sería el primer problema.

## D16 · La magnitud de la desviación es un dato, no una intuición

- **Problema:** el agente trataba igual una temperatura 0.8 °C por encima del umbral que una 6.1 °C por encima, y escalaba todo. La tool solo le decía que había una alerta.
- **Alternativas:** (a) insistir en el prompt para que "sea proporcional"; (b) decidirlo todo con reglas y no darle el dato; (c) calcular el margen en Python, clasificarlo MARGINAL / CLARA / GRAVE y dárselo al agente y a las reglas.
- **Decisión:** (c). La escala está en unidades físicas, no en porcentaje, porque un 5 % sobre una temperatura no significa lo mismo que un 5 % sobre una presión.
- **Justificación:** antes de cambiar de modelo o de pelear con el prompt, convenía preguntarse qué dato le faltaba. No era terquedad del modelo: no podía distinguir lo que nadie le decía. El mismo dato sirve para la regla R2, que ahora inmoviliza solo ante una desviación GRAVE.
- **Riesgo:** los cortes entre MARGINAL, CLARA y GRAVE los elegí yo con criterio de taller, no con datos de fallas reales. Son explícitos y están en un solo lugar (`ESCALA_ALERTAS`) para poder corregirlos; en producción deberían salir del histórico de averías.

## D17 · La memoria es un archivo propio con ventana de 24 horas

- **Problema:** el agente necesita recordar lo que ya concluyó sobre una unidad, pero no todo el historial sirve ni cabe en el prompt.
- **Alternativas:** (a) una tabla más en `flota.db`; (b) un JSONL propio en `data/`; (c) pasar toda la conversación anterior al modelo.
- **Decisión:** (b), con ventana de 24 h y a lo sumo tres interacciones inyectadas en el prompt.
- **Justificación:** la memoria es estado de la aplicación, no dato del negocio: mezclarla con `flota.db` la haría desaparecer cada vez que se reconstruye el escenario. Un archivo aparte se puede leer, borrar y, sobre todo, **apagar** para comprobar que de verdad cambia la decisión (`--sin-memoria`). (c) crecería sin límite, costaría tokens y metería ruido: un reporte de hace tres semanas no dice nada del estado de hoy.
- **Riesgo:** la ventana de 24 h es arbitraria. Un problema que reaparece cada tres días no se detecta como reincidencia; haría falta una segunda ventana, más larga, para patrones crónicos.

## D18 · El timeout retiene con registro, no en silencio

- **Problema:** el plan decía que al vencer el plazo la unidad quedaría retenida "sin orden creada". Al implementarlo no se sostiene: si no se escribe nada, nada impide que la unidad salga, y nadie sabe por qué está retenida.
- **Alternativas:** (a) no escribir nada y confiar en que alguien mire las solicitudes pendientes; (b) inmovilizar igual que si lo hubiera aprobado una persona; (c) crear la orden y pasar la unidad a `RETENIDA_PREVENTIVA`, un estado distinto de `INMOVILIZADA`.
- **Decisión:** (c), con la orden registrando que la aplicó `politica_por_defecto` tras el timeout.
- **Justificación:** no responder tiene que significar algo, y ese algo debe proteger lo más caro: que el bus no salga. Pero tampoco puede confundirse con una decisión humana, por eso el estado es distinto: `RETENIDA_PREVENTIVA` dice "nadie contestó" e `INMOVILIZADA` dice "el jefe de taller decidió". La diferencia importa para el turno siguiente, que ve de inmediato cuál de las dos cosas pasó.
- **Riesgo:** un turno con mucha carga puede acumular retenciones automáticas y paralizar más unidades de las necesarias. La mitigación real no es técnica: es que el plazo (15 min, configurable en `.env`) se ajuste a cómo trabaja el taller.

## D19 · Trazas append-only, unidas por `run_id`

- **Problema:** el resultado del HITL llega minutos u horas después de la ejecución. ¿Se actualiza la línea original o se agrega otra?
- **Alternativas:** (a) reescribir la línea de la ejecución cuando llega la respuesta; (b) una base de datos con una fila por ejecución que se actualiza; (c) append-only, con un evento aparte que comparte el `run_id`.
- **Decisión:** (c).
- **Justificación:** lo que se quiere auditar no es solo *qué* se decidió, sino *cuándo* se decidió cada cosa — cuánto esperó la unidad, si el jefe de taller respondió antes del plazo. Reescribir la línea borraría exactamente eso. Además, un archivo que solo crece no se corrompe a medio camino y se puede copiar mientras el sistema corre.
- **Riesgo:** toda lectura debe reducir por `run_id` quedándose con el último evento, y olvidarlo produce errores silenciosos. Ya me pasó: las métricas informaban tres solicitudes pendientes cuando las tres estaban resueltas. Hay una prueba que lo fija.

## D20 · El timeout no cuenta como decisión humana en la tasa de aprobación

- **Problema:** ¿cómo se calcula la "tasa de aprobación" cuando una de las ramas es que nadie contestó?
- **Alternativas:** (a) aprobadas sobre el total de solicitudes; (b) aprobadas sobre aprobadas más rechazadas, dejando el timeout fuera.
- **Decisión:** (b), y el número de timeouts se informa por separado.
- **Justificación:** la tasa de aprobación responde a "¿el jefe de taller le cree al agente?". Un timeout no dice nada sobre eso: dice que nadie miró. Meterlo en el denominador haría bajar la tasa cuando el problema es de atención, no de calidad de las propuestas. Son dos métricas distintas y hay que poder leerlas por separado.
- **Riesgo:** una tasa de aprobación alta puede convivir con muchos timeouts y dar una impresión falsa de que el sistema funciona bien. Por eso el resumen imprime siempre las tres ramas juntas.
