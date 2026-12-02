# Limitaciones conocidas · C-33

Lo que el sistema **no** hace, no hace bien o hace con supuestos que no se sostendrían en
operación. Está aquí porque reconocerlo vale más que esconderlo, y porque es lo primero
que miraría si tuviera que seguir trabajando en esto.

## Las tres más importantes

### L1 · El sistema inmoviliza de más, por diseño

La política determinista solo puede **endurecer** la propuesta del agente, nunca
ablandarla (D15). La asimetría es deliberada —ninguna alucinación del modelo puede dejar
salir una unidad que las reglas retienen— pero tiene un costo: en casos intermedios el
sistema escala. Sumado a que el agente ya se inclina a la acción más dura, el error del
sistema tiende a "parar un bus que estaba bien".

**Qué lo contiene hoy:** la acción exige aprobación humana y el jefe de taller ve los
motivos concretos, no solo la conclusión. **Qué fallaría al escalar:** fatiga de alertas.
Si el volumen creciera, el jefe de taller empezaría a aprobar sin leer, y el control se
volvería decorativo. La métrica que lo detectaría es la tasa de aprobación cercana al
100 % con tiempos de respuesta cada vez más cortos.

### L2 · Los umbrales y las escalas los elegí yo, no los datos

Los umbrales por modelo los genera la semilla, y los cortes `MARGINAL` / `CLARA` / `GRAVE`
(D16), el umbral de calidad de imagen (D8), el de `no_speech_prob` (D10) y la ventana de
memoria de 24 h (D17) los fijé con criterio razonable, no con histórico de averías. Son
explícitos y están cada uno en un solo lugar del código para poder corregirlos, pero en
producción deberían salir de datos reales de fallas.

Hay un indicio en el propio escenario: la semilla le dio al modelo Scania la presión
mínima más estricta, y por eso **las tres unidades Scania marcan presión baja a la vez**.
Tres motores no fallan el mismo día; un patrón que afecta a todo un modelo apunta al
umbral o a la familia de sensores. El sistema **no detecta ese patrón**: decide unidad por
unidad. Un análisis de flota sería la primera función a agregar.

### L3 · Aprobar no reserva nada, y el estado puede quedar desactualizado

Entre que el agente consulta la ficha y que el jefe de taller aprueba pueden pasar horas.
En ese intervalo nadie vuelve a leer la telemetría ni comprueba si la unidad ya salió a
ruta: la solicitud guarda una foto del momento en que se tomó. Si el taller resolviera el
problema por otro canal, la aprobación seguiría creando la orden igual.

**Mitigación parcial:** la idempotencia por `run_id` evita duplicados, y el `detalle` de la
orden guarda cuándo y quién aprobó. **Lo que falta:** reverificar el estado al reanudar,
como se hizo en el proyecto del Módulo 3.

---

## Otras limitaciones

### Del escenario y los datos

- **Todo es sintético.** Diez unidades, seis rutas, una sola jornada y una fecha fija
  (2026-11-30). No hay estacionalidad, ni turnos, ni varios talleres.
- **El catálogo del taller no tiene "fuga de refrigerante".** La visión sí la distingue,
  pero al registrar la orden se mapea a `SOBRECALENTAMIENTO`, que es el sistema afectado.
  Es una simplificación: el catálogo real debería tener su propio tipo.
- **La telemetría son tres lecturas por unidad, todas de la misma mañana.** No hay series
  largas, así que la "tendencia" se calcula entre dos puntos y no detecta degradaciones
  lentas.

### De la percepción

- **La duración solo se valida en archivos `.wav`.** En `.mp3` o `.m4a` haría falta ffmpeg
  o mutagen, y preferí no sumar una dependencia binaria que complique la reproducibilidad.
- **La transcripción pierde el tono y la urgencia de la voz** (D7). Un mecánico alarmado y
  uno tranquilo producen el mismo texto; solo queda lo que el agente infiere de las
  palabras.
- **`whisper-1` comete errores menores.** En la nota del caso base transcribe "voto vapor"
  en vez de "botó vapor". No afecta la decisión, pero está ahí.
- **La calidad de imagen es un proxy de nitidez y contraste**, calibrado sobre cuatro
  imágenes generadas. Con fotos reales de celular —reflejos, contraluz, lluvia— habría que
  recalibrarlo.
- **Un prompt más estricto puede producir falsos negativos.** La v2 corrigió el falso
  positivo, pero una fuga pequeña o mal iluminada podría pasar como `SIN_HALLAZGO`. En
  este sistema es el error menos malo, porque la telemetría y el dato maestro siguen
  pudiendo levantar la alerta, pero no está medido con casos de fugas leves.

### Del agente y la decisión

- **El reporte del mecánico no tiene respaldo propio.** Si describe un ruido o un olor que
  ningún sensor del escenario mide, el sistema lo escala (`AUDIO_SIN_RESPALDO`) pero no
  puede confirmarlo ni descartarlo.
- **La memoria tiene una sola ventana, de 24 h.** Un problema que reaparece cada tres días
  no se detecta como reincidencia; haría falta una segunda ventana para patrones crónicos.
- **El costo es una estimación** con tarifas configurables. Sirve para comparar ejecuciones
  entre sí, no como factura.
- **No hay evaluación automática del agente.** Las 60 pruebas cubren la parte determinista;
  la calidad de las propuestas del modelo se comprobó a mano sobre siete casos.

### De la operación

- **Un solo proceso, un solo turno.** No hay concurrencia: dos ejecuciones simultáneas
  sobre la misma unidad no se coordinan.
- **SQLite con un archivo local.** Suficiente para el escenario; en producción varios
  talleres escribiendo a la vez necesitarían otra cosa.
- **Las trazas crecen sin rotación** y el archivo de solicitudes tampoco se archiva nunca.
- **No hay autenticación.** `hitl.py aprobar --quien jefe_taller` acepta cualquier nombre:
  el sistema registra quién dijo ser, no quién es. En producción esto es lo primero que
  habría que resolver, porque es justo el punto donde se autoriza el gasto.
