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
