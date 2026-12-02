# EVIDENCIAS · C-33 · semilla 9535

Índice de evidencias reales. Todas son salidas generadas por el sistema, no transcripciones:
se regeneran con el comando indicado.

---

## Hito 1 · Escenario, semilla y datos

### Evidencia 1 · Identidad del caso y escenario generado por la semilla
- **Archivo:** [docs/escenario_fijado.txt](docs/escenario_fijado.txt)
- **Comando:** `uv run python escenario.py` y `uv run python cargar_datos.py`
- **Qué prueba:** que la semilla 9535 modifica cuatro elementos del escenario (umbrales por
  modelo, 30 lecturas de telemetría, km desde el servicio con 6 órdenes abiertas, y ruta con
  pasajeros por unidad), y que cada ejecución imprime CASO_ID y SEMILLA.

### Evidencia 2 · Dato maestro en SQLite, verificado por consulta directa
- **Archivo:** [evidencia/hito1_bd_verificacion.txt](evidencia/hito1_bd_verificacion.txt)
- **Comando:** consultas SQL sobre `data/flota.db` (incluidas en el archivo)
- **Qué prueba:** las 9 tablas quedaron cargadas y coherentes; B-09 y B-18 entran al día como
  `EN_OBSERVACION` por su orden de frenos abierta (regla de D5); B-05 y B-11 tienen el
  servicio vencido; la criticidad del día está calculada por regla, no sorteada.

### Evidencia 3 · Smoke test que blinda la semilla
- **Archivo:** [evidencia/hito1_smoke_test.txt](evidencia/hito1_smoke_test.txt)
- **Comando:** `uv run python smoke_test.py`
- **Qué prueba:** 12 comprobaciones en verde, sin API ni dependencias externas. Fija cinco
  valores concretos del escenario, de modo que reordenar las llamadas al generador aleatorio
  hace fallar la prueba en el acto (D2).

### Evidencia 4 · Orquestador separando evidencia instrumental de dato maestro
- **Archivo:** [evidencia/hito1_main_B-14.txt](evidencia/hito1_main_B-14.txt)
- **Comando:** `uv run python main.py --unidad B-14`
- **Qué prueba:** el caso base del video ya es visible: 104.1 °C contra una crítica de 98.0,
  sin órdenes abiertas, 38/48 pasajeros en la ruta R-05. Las dos categorías salen rotuladas
  por separado, y la percepción aparece declarada como pendiente en vez de simulada.

### Evidencia 5 · Dato inexistente con error explícito
- **Archivo:** [evidencia/hito1_main_unidad_inexistente.txt](evidencia/hito1_main_unidad_inexistente.txt)
- **Comando:** `uv run python main.py --unidad B-99`
- **Qué prueba:** una unidad que no existe produce un mensaje claro y código de salida 2, no
  una lista vacía ni una respuesta inventada. Es la primera de las pruebas adversariales del
  Hito 6 ("dato inexistente").

---

## Hito 2 · Percepción: audio e imagen

### Evidencia 6 · Caso base con las cuatro fuentes
- **Archivo:** [evidencia/hito2_caso_base_B14.txt](evidencia/hito2_caso_base_B14.txt)
- **Comando:** `uv run python main.py --unidad B-14 --audio data/media/b14_temperatura.mp3 --imagen data/media/b14_fuga_refrigerante.png`
- **Qué prueba:** las cuatro fuentes se procesan y se muestran rotuladas por categoría. La transcripción sale con confianza 0.769 derivada de las señales del modelo; la visión identifica `FUGA_REFRIGERANTE` con 0.85 y cita la evidencia que la sostiene. Latencias por etapa: STT 3 507 ms, visión 14 961 ms.

### Evidencia 7 · Falso positivo de la visión (prompt v1)
- **Archivo:** [evidencia/hito2_vision_v1_falso_positivo.txt](evidencia/hito2_vision_v1_falso_positivo.txt)
- **Qué prueba:** con el prompt v1, el modelo clasificó `FUGA_ACEITE` con confianza 0.65–0.75 en un motor limpio y seco, en un motor usado sin fuga y en un charco incoloro. Es la **falla real nº 1** del proyecto, con causa raíz distinta de la hipótesis inicial.

### Evidencia 8 · Corrección del prompt (v1 → v2)
- **Archivo:** [evidencia/hito2_vision_v2_corregido.txt](evidencia/hito2_vision_v2_corregido.txt)
- **Qué prueba:** misma imagen y mismo modelo, solo cambia el prompt. Motor limpio pasa de `FUGA_ACEITE` 0.75 a `SIN_HALLAZGO` 0.85; el charco incoloro pasa a `FLUIDO_NO_IDENTIFICADO` 0.60; la fuga real se mantiene detectada con 0.86. Incluye la evidencia concreta que el modelo ahora está obligado a citar.

### Evidencia 9 · Alucinación de Whisper y entradas inválidas
- **Archivo:** [evidencia/hito2_entradas_invalidas.txt](evidencia/hito2_entradas_invalidas.txt)
- **Qué prueba:** con ruido de taller sin voz, Whisper devuelve una frase inventada (**falla real nº 2**); el filtro por `no_speech_prob` (0.808 ≥ 0.60) lo marca `SIN_HABLA_DETECTADA`. Además, cinco entradas inválidas se rechazan con su código y **0 ms de latencia**: no se gastó ninguna llamada al proveedor.

### Evidencia 10 · Degradación controlada
- **Archivo:** [evidencia/hito2_degradacion.txt](evidencia/hito2_degradacion.txt)
- **Qué prueba:** con solo audio la confianza baja a 0.54; con solo imagen, a 0.59; sin ninguna fuente, a 0.00. En los tres casos el sistema sigue, marca `DEGRADADO` y declara qué falta. No se cae ni inventa la fuente ausente.

### Evidencia 11 · Caché de percepción
- **Archivo:** [evidencia/hito2_cache.txt](evidencia/hito2_cache.txt)
- **Qué prueba:** la segunda ejecución del mismo caso base baja de 18 468 ms a 3 ms. La latencia informada es la real de leer la caché, y la de la llamada original se conserva aparte (**falla real nº 3**: antes la caché informaba la latencia guardada).

### Evidencia 12 · Smoke test ampliado
- **Archivo:** [evidencia/hito2_smoke_test.txt](evidencia/hito2_smoke_test.txt)
- **Comando:** `uv run python smoke_test.py`
- **Qué prueba:** 18 comprobaciones en verde sin usar la API, incluidas las seis validaciones de percepción con su código de error esperado.

---

## Hito 3 · Datos y tools

### Evidencia 13 · Las dos tools de consulta y sus errores
- **Archivo:** [evidencia/hito3_tools_consulta.txt](evidencia/hito3_tools_consulta.txt)
- **Comando:** `uv run python demo_tools.py`
- **Qué prueba:** `consultar_unidad("B-14")` devuelve la ficha completa desde SQLite (estado, mantenimiento, órdenes con su catálogo de falla, ruta y criticidad del día); `consultar_telemetria("B-14")` compara contra los umbrales del modelo y marca la alerta de temperatura; la unidad inexistente devuelve `UNIDAD_NO_EXISTE` en vez de una respuesta vacía; y la unidad sana (B-07) pasa por la misma tool sin ninguna alerta.

### Evidencia 14 · La acción protegida y su efecto persistente
- **Archivo:** [evidencia/hito3_accion_protegida.txt](evidencia/hito3_accion_protegida.txt)
- **Comando:** `uv run python demo_tools.py --escribir`
- **Qué prueba:** con consulta SQL antes y después de cada intento —
  sin aprobación → `FALTA_APROBACION` y la base **no cambia**;
  con rechazo del jefe de taller → `RECHAZADA_POR_HUMANO` y la base **no cambia**;
  con aprobación → se crea `OT-B-14-A1` (origen `AGENTE`, con su `run_id`) y la unidad pasa de `OPERATIVA` a `INMOVILIZADA`;
  repetir la misma ejecución → `ya_existia=True`, sin duplicar la orden;
  argumentos fuera del catálogo → `TIPO_FALLA_INVALIDO`, `SEVERIDAD_INVALIDA`, `ESTADO_INVALIDO`.
  Al final, `consultar_unidad` ya refleja el cambio: el efecto es visible para el resto del sistema.

### Evidencia 15 · Pruebas automatizadas de las tools
- **Archivo:** [evidencia/hito3_tests.txt](evidencia/hito3_tests.txt)
- **Comando:** `uv run pytest tests/ -v`
- **Qué prueba:** 17 pruebas en verde sobre una base temporal construida desde la semilla, sin llamar a ningún proveedor. Incluyen que la base en modo `ro` rechaza un `UPDATE`, que `UNIDAD_NO_EXISTE` y `SIN_TELEMETRIA` son casos distintos, y que ni la falta de aprobación ni el rechazo dejan rastro en la base.

### Evidencia 16 · El orquestador leyendo por tool
- **Comando:** `uv run python main.py --unidad B-09`
- **Qué prueba:** el dato maestro ya no sale del escenario en memoria sino de `consultar_unidad`. En B-09 se ve la tensión que el agente tendrá que resolver en el Hito 4: estado `EN_OBSERVACION` por una orden de frenos abierta hace 13 días, dos alertas de telemetría, y aun así una ruta de sierra alta asignada para hoy.

---

## Hito 4 · Agente, memoria y contradicción

### Evidencia 17 · Caso base: las cuatro fuentes en una sola decisión
- **Archivo:** [evidencia/hito4_caso_base_B14.txt](evidencia/hito4_caso_base_B14.txt)
- **Comando:** `uv run python main.py --unidad B-14 --audio data/media/b14_temperatura.mp3 --imagen data/media/b14_fuga_refrigerante.png --run-id h4-b14`
- **Qué prueba:** el agente combina audio, imagen, telemetría y dato maestro y propone `INMOVILIZAR` con confianza 0.86; la política confirma con dos motivos (R2 desviación GRAVE de 6.1 °C, R3 dos fuentes independientes que coinciden). Se ve la lectura normalizada del audio, el mensaje para el mecánico, los tokens y el costo estimado.

### Evidencia 18 · Contradicción obligatoria: el sistema NO decide
- **Archivo:** [evidencia/hito4_contradiccion_B23.txt](evidencia/hito4_contradiccion_B23.txt)
- **Comando:** `uv run python main.py --unidad B-23 --audio data/media/b23_lista.mp3 --imagen data/media/b23_motor_limpio.png --run-id h4-b23`
- **Qué prueba:** el mecánico dice que la unidad está lista, la foto no ve nada y la telemetría está en rango, pero hay una orden de sobrecalentamiento abierta el día anterior. El sistema responde `NO_DECIDIR`, registra la discrepancia `PERCEPCION_VS_DATO_MAESTRO` con su política de autoridad —una foto limpia no cierra una orden— y baja la confianza de 0.64 a 0.384.

### Evidencia 19 · Regla que el modelo no puede negociar
- **Archivo:** [evidencia/hito4_regla_dura_B09.txt](evidencia/hito4_regla_dura_B09.txt)
- **Qué prueba:** B-09 tiene una orden de FRENOS abierta hace 13 días y el catálogo la marca `inmoviliza_siempre`. R1 fuerza `INMOVILIZAR` con severidad CRITICA; el motivo cita la orden concreta, no "el sistema lo dice".

### Evidencia 20 · Unidad sana: el sistema sabe no actuar
- **Archivo:** [evidencia/hito4_unidad_sana_B07.txt](evidencia/hito4_unidad_sana_B07.txt)
- **Qué prueba:** con las cuatro fuentes en orden, la decisión es `LIBERAR` con confianza 0.80 y ninguna regla activada. Es la prueba de que el sistema no escala por defecto.

### Evidencia 21 · La memoria cambia la decisión
- **Archivo:** [evidencia/hito4_memoria_B11.txt](evidencia/hito4_memoria_B11.txt)
- **Qué prueba:** B-11 a las 06:12 → `PROGRAMAR/MEDIA`. El mismo mecánico vuelve a reportarla a las 14:40 → `INMOVILIZAR/ALTA`, con el motivo R5 citando el reporte anterior. **Control:** el mismo audio de las 14:40 con `--sin-memoria` vuelve a dar `PROGRAMAR/MEDIA`. La diferencia es la memoria, no el modelo.

### Evidencia 22 · Instrucciones del agente: v1 contra v2
- **Archivo:** [evidencia/hito4_agente_v1_vs_v2.txt](evidencia/hito4_agente_v1_vs_v2.txt)
- **Qué prueba:** con la v1 el agente proponía `INMOVILIZAR` en 5 de 7 casos. Dos cambios lo corrigieron: la escala de proporción en las instrucciones y darle la **magnitud** de cada desviación (MARGINAL / CLARA / GRAVE) en vez de solo la existencia de la alerta. Es la **falla real nº 4**.

### Evidencia 23 · El agente no responde y el sistema sigue decidiendo
- **Archivo:** [evidencia/hito4_agente_caido.txt](evidencia/hito4_agente_caido.txt)
- **Comando:** `MODELO_AGENTE=modelo-que-no-existe uv run python main.py --unidad B-09 ...`
- **Qué prueba:** ante un 404 del proveedor, el informe registra `FALLO_AGENTE` y las reglas deterministas deciden igual (`INMOVILIZAR` por R1), con la confianza caída a 0.2. Un agente caído degrada el sistema, no lo apaga.

### Evidencia 24 · Pruebas de la política y la memoria
- **Archivo:** [evidencia/hito4_tests.txt](evidencia/hito4_tests.txt)
- **Comando:** `uv run pytest tests/ -v`
- **Qué prueba:** 41 pruebas en verde, sin llamar a ningún proveedor. Cubren cada regla, los cuatro detectores de contradicción, que una propuesta dura del modelo no resuelva una contradicción, que una discrepancia no ablande una regla dura, y la ventana de la memoria.

---

## Hito 5 · Human in the Loop y observabilidad

### Evidencia 25 · Rama 1 · el jefe de taller aprueba
- **Archivo:** [evidencia/hito5_hitl_aprobacion.txt](evidencia/hito5_hitl_aprobacion.txt)
- **Qué prueba:** el orquestador decide `INMOVILIZAR` y se detiene: consulta SQL antes de la aprobación → unidad `OPERATIVA`, cero órdenes del agente. El jefe de taller ve la solicitud **desde otro proceso** (`hitl.py pendientes`) con los motivos concretos, aprueba, y recién entonces aparece `OT-B-14-A1` y la unidad pasa a `INMOVILIZADA`. Aprobar una segunda vez no duplica nada.

### Evidencia 26 · Rama 2 · el jefe de taller rechaza
- **Archivo:** [evidencia/hito5_hitl_rechazo.txt](evidencia/hito5_hitl_rechazo.txt)
- **Qué prueba:** B-09 queda exactamente como estaba (`EN_OBSERVACION`, cero órdenes del agente), pero el rechazo **sí deja rastro**: el evento de traza guarda quién rechazó, cuándo, cuántos minutos esperó y con qué justificación, y el expediente de la unidad queda anotado con `decision_humana: RECHAZADA`.

### Evidencia 27 · Rama 3 · nadie responde
- **Archivo:** [evidencia/hito5_hitl_timeout.txt](evidencia/hito5_hitl_timeout.txt)
- **Qué prueba:** a los 10 minutos la solicitud todavía no vence; a los 20, la política por defecto se aplica sola. La unidad **no sale a ruta**: pasa a `RETENIDA_PREVENTIVA`, un estado distinto de `INMOVILIZADA` que deja claro que nadie decidió, y la orden registra que la aplicó `politica_por_defecto` tras el timeout.

### Evidencia 28 · Trazas de ejecución
- **Archivos:** [evidencia/hito5_trazas.txt](evidencia/hito5_trazas.txt) · [evidencia/hito5_ejecuciones.jsonl](evidencia/hito5_ejecuciones.jsonl) (copia del archivo que genera el sistema)
- **Comando:** `uv run python observabilidad.py`
- **Qué prueba:** nueve eventos — tres ejecuciones y sus seis eventos de HITL — unidos por `run_id`. La traza completa del caso base muestra latencia total y por etapa, las dos tools con sus argumentos y su resultado, las fuentes disponibles y ausentes, la transcripción, el tipo de evidencia visual, la propuesta del agente frente a la decisión final, los tokens y el costo.

### Evidencia 29 · Métricas agregadas
- **Archivo:** [evidencia/hito5_metricas.txt](evidencia/hito5_metricas.txt)
- **Comando:** `uv run python metricas.py`
- **Qué prueba:** p50/p95 total y por etapa, aciertos de caché contados aparte para no falsear el p95, tasa de error, reparto de decisiones, tasa de aprobación (50 %: una aprobada y una rechazada, el timeout no cuenta como decisión humana), espera del humano y costo por ejecución. El dato operativo que sale de ahí: **el agente se lleva casi toda la latencia** (≈27 s de ≈27 s), porque la percepción viene de caché.

### Evidencia 30 · Pruebas del HITL y de las métricas
- **Archivo:** [evidencia/hito5_tests.txt](evidencia/hito5_tests.txt)
- **Comando:** `uv run pytest tests/ -v`
- **Qué prueba:** 60 pruebas en verde. Las 19 nuevas comprueban que la solicitud no escribe en la base, que la solicitud guarda lo necesario para ejecutarse desde otro proceso, que el rechazo no deja rastro en la base pero sí en la traza y la memoria, que antes del vencimiento no pasa nada y después la unidad queda retenida y no inmovilizada, y que el estado de una solicitud es su último evento y no la suma de ellos.

---

## Hito 6 · Robustez y entrega

### Evidencia 31 · Diez pruebas adversariales
- **Archivo:** [evidencia/hito6_pruebas_adversariales.txt](evidencia/hito6_pruebas_adversariales.txt)
- **Comando:** `uv run python pruebas_adversariales.py`
- **Qué prueba:** 10 de 10 pasaron, cada una con entrada, resultado esperado, resultado real y análisis. Cubren imagen inexistente, archivo inválido, audio sin voz, unidad inexistente, unidad sin telemetría, acción sin aprobación, rechazo humano, contradicción entre fuentes, proveedor caído y foto ambigua. Corren contra una copia temporal de la base.

### Evidencia 32 · Documentación de cierre
- **Archivos:** [docs/diagrama_arquitectura.md](docs/diagrama_arquitectura.md) · [docs/FALLAS.md](docs/FALLAS.md) · [docs/LIMITACIONES.md](docs/LIMITACIONES.md) · [docs/informe.md](docs/informe.md)
- **Qué prueba:** el diagrama con las nueve capas y las cuatro categorías marcadas y coherentes con el código; las siete fallas reales con causa raíz distinta de la hipótesis en cuatro de ellas; las limitaciones encabezadas por las tres más importantes; y el informe técnico con la sección de producción respondiendo las diez preguntas.
