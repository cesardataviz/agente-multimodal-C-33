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
