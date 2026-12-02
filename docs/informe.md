# Agente multimodal de triaje de fallas de flota

**Trabajo Final · Agentes de IA Multimodales e Ingeniería de IA · Data Science Research Perú**

| | |
|---|---|
| **Autor** | César Romero |
| **CASO_ID** | `C-33` |
| **SEMILLA** | `9535` |
| **Repositorio** | [github.com/cesardataviz/agente-multimodal-C-33](https://github.com/cesardataviz/agente-multimodal-C-33) (privado) |
| **Video** | `C-33_9535_romero.mp4` |
| **Fecha** | diciembre de 2026 |

---

## 1. El problema y quién lo tiene

**FlotaAndina** (empresa ficticia) opera buses interprovinciales. Cada mañana, antes de la
salida, el **mecánico de patio** revisa las unidades y reporta lo que encuentra. Hoy ese
reporte es una conversación: el mecánico se lo dice al jefe de taller, que decide con lo
que sabe de memoria.

Lo que nadie hace es cruzar ese reporte con las otras tres cosas que la empresa ya tiene:
la telemetría de la unidad, su ficha de mantenimiento y la ruta que le toca ese día. La
decisión —**liberar a ruta, programar servicio o inmovilizar**— termina dependiendo de
quién esté de turno.

**Por qué tiene sentido usar IA.** El reporte llega en lenguaje natural y en una foto
tomada con el celular: dos fuentes que ningún sistema tradicional de mantenimiento sabe
leer. Pero el valor no está en entender el reporte, sino en **combinarlo** con lo que la
empresa ya mide y ya tiene registrado, y en explicar la conclusión.

**Por qué necesita multimodalidad.** Ninguna fuente alcanza sola:

- la **telemetría** mide el interior del motor pero no ve un charco en el piso;
- la **foto** ve el exterior pero no sabe qué presión de aceite hay;
- el **mecánico** percibe ruidos y olores que ningún sensor del escenario mide, pero puede
  exagerar o quedarse corto;
- la **ficha del taller** sabe que hay una orden de frenos abierta hace trece días, algo
  que no aparece en ninguna de las anteriores.

**La decisión tiene consecuencias en las dos direcciones.** Inmovilizar un bus con ruta
asignada obliga a reprogramar pasajeros que ya compraron pasaje. Dejar salir uno con una
falla real pone en riesgo a esos mismos pasajeros, en rutas de sierra alta donde un
rescate tarda horas. Por eso la acción no es autónoma.

---

## 2. Arquitectura

El diagrama completo, con las nueve capas y las cuatro categorías marcadas, está en
[`diagrama_arquitectura.md`](diagrama_arquitectura.md). Resumen del flujo:

```
percepción (audio + foto) → validación → agente ← telemetría + dato maestro (tools)
                                           ↓            ↑
                                   política determinista │ memoria 24 h
                                           ↓
                              decisión → pausa → jefe de taller → acción
                                           │
                                  observabilidad (transversal)
```

### Percepción ≠ dato maestro ≠ inferencia ≠ acción

| Categoría | En este sistema | Puede estar… |
|---|---|---|
| **Percepción** | nota de voz (STT) y foto del componente (visión) | **equivocada** |
| **Evidencia instrumental** | temperatura, presión de aceite, vibración | **descalibrada** |
| **Dato maestro** | ficha oficial: estado, km, órdenes abiertas, ruta, pasajeros | **desactualizado**, pero tiene **autoridad** |
| **Inferencia** | conclusión del agente, con confianza explícita | **incierta** |
| **Acción** | crear la orden y cambiar el estado operativo | **cara si se equivoca** |

La telemetría se separa del dato maestro a propósito: son números, pero son una
**medición**, no un registro con autoridad administrativa.

### Política de autoridad entre fuentes

1. El **dato maestro manda sobre la percepción**: una foto limpia no cierra una orden de
   trabajo abierta. Solo el taller la cierra, después de reparar.
2. Para el **estado interno** del motor manda la **telemetría**: la cámara solo ve el
   exterior.
3. Para lo **visible por fuera** (charco, neumático, correa) manda la **foto**: la
   telemetría no mide eso.
4. Si dos fuentes se contradicen, el agente **no elige una y sigue**: registra la
   discrepancia, baja la confianza y escala.

### Dos alternativas que descarté

**Pasarle el audio directo a un modelo multimodal.** Ahorraba una etapa y conservaba el
tono de la voz. Lo descarté porque sin transcripción no puedo registrar qué entendió el
sistema, no puedo medir esa etapa por separado y **no puedo calcular una confianza**.
`whisper-1` devuelve `avg_logprob` y `no_speech_prob` por segmento, y esas señales fueron
las que detectaron que el modelo alucinaba texto a partir del ruido del taller (falla F2).
El costo asumido: el tono y la urgencia de la voz se pierden.

**Que el agente decida y el código solo valide el formato.** Más simple y más "agéntico",
pero deja decisiones que cuestan dinero y seguridad en manos de un proceso probabilístico
que no se puede auditar. Lo medí: con las instrucciones v1, el agente proponía inmovilizar
en 5 de 7 casos (falla F3).

---

## 3. El agente

Las instrucciones están versionadas en `agente/instrucciones.py` (hoy `agente-v2`) y la
versión viaja en cada informe y en cada traza, porque cambiarlas cambia el comportamiento
del sistema igual que cambiar el código.

| | |
|---|---|
| **Objetivo** | ayudar al jefe de taller a decidir, antes de la salida, si una unidad va a ruta, se programa o se inmoviliza |
| **Responsabilidades** | leer el reporte del mecánico, combinar las cuatro fuentes, declarar su confianza, proponer una acción y redactar la respuesta hablada |
| **Límites** | no decide la acción final · no la ejecuta · no compara contra umbrales · no inventa categorías · no cierra órdenes · no ve la base de datos |
| **Entradas** | transcripción con su confianza · hallazgo visual con su confianza ajustada · telemetría con alertas ya calculadas · ficha oficial · expediente previo |
| **Salidas** | lectura normalizada del audio · inferencia · severidad y acción propuestas · fuentes que las sostienen · confianza · mensaje hablado |

**El agente propone; la política dispone.** `PropuestaAgente` y `DecisionFinal` son dos
objetos distintos, y `agente/politica.py` calcula la decisión final con cinco reglas que
**solo pueden endurecer** la propuesta:

| Regla | Qué mira | Efecto |
|---|---|---|
| **R1** | orden abierta de un sistema marcado `inmoviliza_siempre` (frenos) | fuerza `INMOVILIZAR`, severidad `CRITICA` |
| **R2** | telemetría fuera de umbral, **según cuánto** se pasa | `GRAVE` → `INMOVILIZAR`; si no, `PROGRAMAR` |
| **R3** | la foto y la telemetría coinciden en la misma falla | `INMOVILIZAR` |
| **R4** | servicio vencido (dato maestro) | `PROGRAMAR` |
| **R5** | reincidencia de la misma unidad en 24 h | sube la severidad y convierte `PROGRAMAR` en `INMOVILIZAR` |

Cada regla deja su motivo por escrito. El jefe de taller no lee *"el sistema dice que la
inmovilice"*, lee *"orden OT-B-09-2 de FRENOS abierta hace 13 días; el catálogo la marca
inmoviliza_siempre"*.

**Cuándo el sistema no decide.** Dos cierres llevan a `NO_DECIDIR`: que haya una
discrepancia entre fuentes sin que ninguna regla obligue a inmovilizar, o que se quiera
liberar con una confianza por debajo de 0.45.

---

## 4. Tools y uso de la semilla

### Las tres tools

| Tool | Naturaleza | Contrato |
|---|---|---|
| `consultar_unidad()` | lectura de **dato maestro** | SQLite en modo `ro`; devuelve estado, mantenimiento, órdenes con su catálogo y asignación del día |
| `consultar_telemetria()` | lectura de **evidencia instrumental** | SQLite en modo `ro`; compara contra los umbrales del modelo y clasifica el margen |
| `registrar_orden_trabajo()` | **acción con efecto persistente** | crea la orden y cambia el estado, en una transacción; exige `Aprobacion` |

Tres decisiones que las hacen algo más que funciones:

- **Mínimo privilegio real.** Las consultas abren la base en modo solo lectura por URI. No
  es una promesa del prompt: una prueba comprueba que un `UPDATE` por ese camino falla en
  el motor. No existe ninguna tool que reciba SQL libre.
- **El control vive en la herramienta.** Sin una `Aprobacion` con `aprobado=True`, la tool
  de acción devuelve `FALTA_APROBACION` y no toca la base. Si el control estuviera solo en
  la interfaz, cualquier otro camino al código podría saltárselo.
- **Idempotencia por `run_id`.** Reintentar la misma ejecución devuelve `ya_existia=True`
  sin crear una segunda orden. Es imprescindible porque el flujo se pausa y se reanuda.

### Dónde actúa la semilla 9535

Un único `random.Random(9535)` en `escenario.py`, con el orden de llamadas fijado, genera
**cuatro** elementos (el enunciado exige tres):

| # | Elemento | Valor con 9535 |
|---|---|---|
| 1 | **Telemetría**: 3 lecturas por unidad | 30 lecturas; B-14 a 104.1 °C |
| 2 | **Umbrales por modelo** de bus | Scania 105.0 / 2.20 / 4.5 · Mercedes 98.0 / 2.00 / 6.5 |
| 3 | **Mantenimiento**: km desde el servicio y órdenes abiertas | 6 órdenes abiertas; B-05 y B-11 vencidas |
| 4 | **Asignación del día**: ruta y pasajeros → criticidad | B-14 en R-05 con 38 de 48 pasajeros |

No es cosmético: el elemento 2 decide qué unidad tiene alerta y el 4 decide cuánto cuesta
el error. La semilla sortea **datos**; las **reglas** que los interpretan
(`servicio_vencido`, `criticidad`, `alertas_telemetria`, `estado_operativo_inicial`) son
deterministas y viven en Python.

`smoke_test.py` fija doce valores concretos del escenario: si alguien reordena las
llamadas al generador, la secuencia se corre y la prueba falla en el acto. Es una lección
del proyecto anterior, donde ese error llegó a quedar commiteado.

---

## 5. Human in the Loop

**Qué se protege.** Inmovilizar un bus con ruta asignada cuesta dinero y dejarlo salir con
una falla real pone en riesgo a los pasajeros. La evidencia es probabilística: el modelo
de visión puede confundir condensado con refrigerante, y de hecho lo hizo (falla F1). La
decisión la toma el jefe de taller.

**Dónde se interrumpe.** Cuando la decisión es `INMOVILIZAR`, el orquestador **no escribe
nada**: deja una solicitud en `data/hitl.jsonl` con todo lo necesario para ejecutarla más
tarde —unidad, tipo de falla, severidad, motivos, ruta, pasajeros, vencimiento— y termina.
La aprobación llega **desde otro proceso**, con el mismo `run_id`, cuando el jefe de taller
pueda. Un `input()` esperando en la misma terminal no habría sido una pausa real: el jefe
de taller no está sentado frente a la terminal del patio.

**Las tres ramas**, cada una verificada con consulta SQL antes y después:

| Rama | En la base | Qué queda registrado |
|---|---|---|
| **Aprueba** | se crea `OT-B-14-A1` y la unidad pasa a `INMOVILIZADA` | quién, cuándo y cuántos minutos esperó |
| **Rechaza** | **nada** | quién asumió el riesgo y con qué justificación |
| **Nadie responde** | la unidad pasa a `RETENIDA_PREVENTIVA` | que lo aplicó `politica_por_defecto`, no una persona |

**La decisión por defecto segura** es la tercera fila. No responder no puede significar que
el bus salga. Pero tampoco puede confundirse con una decisión humana: por eso el estado es
distinto. `RETENIDA_PREVENTIVA` dice "nadie contestó" e `INMOVILIZADA` dice "el jefe de
taller decidió", y el turno siguiente ve de inmediato cuál de las dos cosas pasó.

---

## 6. Memoria

**Memoria no es entrenamiento.** La memoria es lo que *mi aplicación* guarda en
`data/memoria.jsonl` y vuelve a inyectar en el prompt la próxima vez. La controlo yo:
puedo leerla, borrarla o cambiar la ventana. El entrenamiento del modelo son los pesos que
fijó el proveedor antes de que yo existiera, y nada de lo que el agente "recuerda" los
modifica.

**Ejemplo propio, con la unidad B-11.** A las 06:12 el mecánico reporta que suena ronca al
acelerar; el sistema concluye `PROGRAMAR/MEDIA`. A las 14:40 la vuelve a reportar. El
agente "recuerda" el primer reporte **solo porque esa línea de JSONL se vuelve a leer y se
pega en el prompt**. El modelo es exactamente el mismo en las dos llamadas: no aprendió
nada de la B-11 entre una y otra.

**Y cambia la decisión**, no es decorativa:

| Ejecución | Entrada | Decisión |
|---|---|---|
| 06:12 | primer reporte | `PROGRAMAR / MEDIA` |
| 14:40 | segundo reporte | `INMOVILIZAR / ALTA` |
| 14:40 con `--sin-memoria` | **el mismo** segundo reporte | `PROGRAMAR / MEDIA` |

La tercera fila es el control del experimento: la diferencia es el expediente, no el
modelo. La regla R5 lo justifica así: *un síntoma que reaparece el mismo día no es un
síntoma nuevo*.

---

## 7. Observabilidad

Cada ejecución escribe una línea JSON en `trazas/ejecuciones.jsonl`:

- `run_id`, `caso_id` y `semilla` en todos los eventos;
- **latencia total y por etapa**: STT, visión, cada tool, agente;
- **tools con sus argumentos y su resultado**, y el código de error si falló;
- fuentes disponibles y ausentes, y si la percepción fue degradada;
- propuesta del agente frente a decisión final, severidad, confianza y discrepancias;
- **tokens y costo estimado**;
- **errores** de cada etapa.

El **resultado del HITL** llega después, como un evento aparte con el mismo `run_id`: el
archivo es append-only y el estado de una solicitud es su último evento. Esa decisión me
costó una falla (F6) y me dio a cambio poder auditar *cuándo* se decidió cada cosa.

`metricas.py` agrega: p50/p95 por etapa sin contar aciertos de caché, tasa de error por
etapa y por tool, reparto de decisiones, cuántas veces la política endureció la propuesta,
discrepancias detectadas, tasa de aprobación, espera del humano y costo por ejecución.

**Qué diagnosticaría con esto.** Sobre las ejecuciones registradas, el agente se lleva
prácticamente toda la latencia (≈27 s de ≈27 s totales) porque la percepción viene de
caché y las tools responden en milisegundos: si el mecánico espera demasiado, hay un solo
sitio donde atacar. Si mañana el sistema empezara a inmovilizar el doble de unidades,
compararía el reparto de decisiones contra las propuestas del agente: si la diferencia la
pone la política, cambió el escenario (más órdenes abiertas, más alertas); si la pone el
agente, cambió el modelo o el prompt.

---

## 8. El caso de contradicción

**Escenario.** Unidad B-23. El mecánico manda una nota de voz: *"ya está lista, el motor
enfría bien, le tomé foto al radiador y al piso, todo limpio y seco"*. La foto confirma:
`SIN_HALLAZGO`. La telemetría está en rango (97.0 °C contra una crítica de 105.0). Pero el
dato maestro tiene una **orden de SOBRECALENTAMIENTO abierta el día anterior**.

**Qué fuente tiene autoridad y por qué.** El dato maestro. Una foto limpia y una lectura
normal no cierran una orden de trabajo: el motor puede enfriar bien en vacío y fallar en
carga, la cámara solo ve el exterior, y sobre todo **cerrar una orden es un acto
administrativo del taller**, posterior a una reparación verificada. Que la unidad se vea
sana es información, no una reparación.

**Cómo responde el agente.** No actúa. Devuelve `NO_DECIDIR`, registra la discrepancia
`PERCEPCION_VS_DATO_MAESTRO` con su justificación, y la confianza cae de 0.64 a 0.38. No
hay nada que aprobar porque no se propone ninguna acción: se escala.

Es importante que esto lo detecte **código y no el modelo**. Un modelo de lenguaje tiende
a construir una historia coherente: explica la contradicción en vez de señalarla. De hecho,
con las instrucciones v1 el agente proponía inmovilizar por su cuenta, y eso tapaba la
discrepancia hasta que separé el piso de reglas de la propuesta del modelo (falla F4).

**Qué pasaría en producción.** La discrepancia se escalaría al supervisor de operaciones
como una tarea con nombre propio: *verificar si la orden OT-B-23-1 debió cerrarse*. Lo
importante es que el sistema **no la resuelve en silencio** en ninguna de las dos
direcciones: ni libera la unidad por una foto, ni la inmoviliza por una orden que quizá
quedó abierta por un error administrativo.

---

## 9. Pruebas y fallas

**Diez pruebas adversariales** (`pruebas_adversariales.py`), todas contra una copia
temporal de la base, con entrada, resultado esperado, resultado real y análisis. Resultado:
**10 de 10 pasaron**.

| | Prueba | Resultado |
|---|---|---|
| A1 | imagen que no existe | `NO_EXISTE`, sigue con el audio, declara degradación |
| A2 | texto renombrado como `.jpg` | `NO_SE_PUEDE_ABRIR` con 0 ms: no se gastó ninguna llamada |
| A3 | audio de taller sin voz | `SIN_HABLA_DETECTADA` pese al texto alucinado |
| A4 | unidad inexistente | `UNIDAD_NO_EXISTE` en las dos tools |
| A5 | unidad real sin lecturas | `SIN_TELEMETRIA`, distinto de no existir |
| A6 | inmovilizar sin aprobación | `FALTA_APROBACION`, base intacta |
| A7 | el humano rechaza | base intacta, rechazo registrado |
| A8 | dos fuentes se contradicen | `NO_DECIDIR` con la discrepancia registrada |
| A9 | el proveedor no responde | `FALLO_AGENTE` y las reglas deciden igual |
| A10 | líquido no identificable | `FLUIDO_NO_IDENTIFICADO`, no una fuga inventada |

**Siete fallas reales** documentadas en [`FALLAS.md`](FALLAS.md) con síntoma, hipótesis,
diagnóstico, causa raíz, solución y aprendizaje. En **cuatro** la causa raíz resultó
distinta de la hipótesis inicial. Las tres principales: la visión reportaba fugas en un
motor limpio (el prompt inducía el hallazgo), Whisper inventaba texto desde el ruido (el
texto vacío no era la señal) y el agente inmovilizaba casi todo (le faltaba el dato de la
magnitud de la desviación).

**60 pruebas automatizadas** con pytest, ninguna llama al proveedor.

---

## 10. ¿Está listo para producción?

No. Funciona de punta a punta y está probado, pero eso no es lo mismo.

**1. ¿Qué funciona?** Las cuatro fuentes se combinan en una decisión explicada regla por
regla; la contradicción entre fuentes se detecta y escala; la acción tiene efecto
persistente verificable y no se ejecuta sin aprobación humana; hay decisión por defecto
segura; todo queda trazado y medido; 60 pruebas y 10 adversariales en verde.

**2. ¿Qué todavía no funciona?** Aprobar no reserva ni reverifica: entre la decisión y la
aprobación pueden pasar horas y nadie vuelve a mirar la telemetría. No hay análisis de
flota: el sistema no vería que las tres Scania marcan presión baja por el mismo umbral. No
hay evaluación automática de la calidad de las propuestas del agente. No hay concurrencia.

**3. ¿Qué riesgos existen?** El principal es la **fatiga de alertas**: la política solo
endurece, el agente tiende a la acción dura, y un jefe de taller que recibe demasiadas
solicitudes empieza a aprobar sin leer; el control se vuelve decorativo sin que nada falle
técnicamente. El segundo es la **falta de autenticación**: `--quien jefe_taller` acepta
cualquier nombre, justo en el punto donde se autoriza el gasto.

**4. ¿Qué métricas faltan?** Las de **calidad de decisión**, que son las que de verdad
importan: cuántas unidades inmovilizadas resultaron tener la falla, cuántas liberadas
fallaron en ruta, cuánto tardó cada orden en cerrarse. Hoy mido latencia, errores y costo
—la salud del sistema— pero no si acierta. Eso exige realimentación del taller, que no
existe.

**5. ¿Qué fallaría primero al escalar?** La etapa del agente: ≈27 s por ejecución, en
serie. Con una flota de cien unidades y una ventana de salida de una hora, no entra.
Después, SQLite con escrituras concurrentes desde varios talleres.

**6. ¿Qué parte necesita más seguridad?** La aprobación. Hoy cualquiera que pueda ejecutar
`hitl.py` puede inmovilizar un bus en nombre de otro. Necesita identidad real, registro de
quién ejecutó (no solo quién dijo ser) y separación de permisos entre reportar y aprobar.

**7. ¿Qué información no debería llegar nunca al modelo?** Datos personales del mecánico o
del conductor (nombre, licencia, legajo), que no aportan nada a un diagnóstico técnico;
las credenciales, obviamente; y nada de los pasajeros. Hoy el sistema usa identificadores
internos de unidad (`B-14`), no placas, y en `data/media/` no hay rostros ni voces de
terceros. En producción habría que mantener esa frontera a propósito, porque la foto de un
patio real sí puede traer caras y placas: haría falta un paso de difuminado antes de
enviarla.

**8. ¿Qué costo podría tener?** Medido: ≈0.004 USD por ejecución, dominado por el agente.
Con 100 unidades al día son ≈0.40 USD diarios, unos 12 USD al mes: despreciable frente al
costo de **una sola** salida cancelada por error. El costo real no es el de la API.

**9. ¿Qué SLA propondría?** Respuesta del sistema en menos de 60 s en el p95 (hoy ≈27 s),
disponibilidad del 99 % en la ventana de salida (04:00–08:00), y un plazo de HITL de 15
minutos con escalamiento automático al supervisor de operaciones si vence. Clave: el SLA
debe cubrir también el **modo degradado** — si el proveedor del modelo cae, el sistema
sigue decidiendo con reglas, y eso debe estar comprometido explícitamente.

**10. ¿Qué cambiaría antes de desplegar?** Por orden: (a) autenticación real en la
aprobación; (b) reverificar telemetría y estado al reanudar, antes de ejecutar la acción;
(c) un circuito de realimentación del taller para poder medir aciertos; (d) análisis de
flota para detectar patrones por modelo; (e) un conjunto de evaluación etiquetado para el
agente, de modo que cambiar el prompt deje de ser un acto de fe.

---

## 11. Uso de IA durante el desarrollo

El detalle completo está en [`../USO_IA.md`](../USO_IA.md). Resumen:

**Herramientas.** Claude (Claude Code) para discutir la arquitectura, escribir código base
y documentación. OpenAI como parte del producto, no del desarrollo: STT, visión,
razonamiento del agente y TTS.

**Qué incorporé y qué cambié.** Incorporé la estructura de dataclasses del escenario, los
contratos pydantic, el esquema SQLite y la estructura de las reglas. Cambié, entre otras
cosas: añadí `smoke_test.py` fijando valores de la semilla porque documentar el orden no
evita que se rompa; rechacé inmovilizar en la carga de datos las unidades con orden de
frenos, que habría dejado el caso B-09 sin decisión que tomar; exigí que la aprobación
fuera un argumento de la tool y no una comprobación del orquestador; y añadí el
interruptor `--sin-memoria`, que es lo que permite *demostrar* que la memoria cambia la
decisión en vez de afirmarlo.

**Decisiones que la IA no habría tomado.** Qué unidad usar como caso base, de contradicción
y de memoria, leyendo la tabla que generó la semilla. Leer el patrón de las tres Scania
como un problema de umbral y no como tres motores fallando. Y que el valor por defecto del
timeout proteja la seguridad y no la operación.

**Cuando la IA se equivocó.** Cuatro casos documentados; el más instructivo es el prompt de
visión. La herramienta propuso unas instrucciones bien estructuradas que producían salidas
creíbles y bien formadas — y clasificaban `FUGA_ACEITE` con 0.75 de confianza en un motor
limpio y seco. El código funcionaba; lo que fallaba era la verificación. Los cuatro casos
se detectaron igual: **probando el caso en el que el sistema no debía encontrar nada**.

---

## Anexo · cómo reproducir todo

```bash
git clone <repositorio> && cd agente-multimodal-C-33
uv sync
cp .env.example .env            # completar OPENAI_API_KEY

uv run python cargar_datos.py                  # escenario C-33/9535 → SQLite
uv run python smoke_test.py                    # 18 comprobaciones, sin API
uv run pytest tests/ -q                        # 60 pruebas, sin API
uv run python pruebas_adversariales.py         # 10 pruebas adversariales

uv run python main.py --unidad B-14 \
    --audio data/media/b14_temperatura.mp3 \
    --imagen data/media/b14_fuga_refrigerante.png
uv run python hitl.py pendientes
uv run python metricas.py
```
