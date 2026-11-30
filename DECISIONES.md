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
