# Agente multimodal de triaje de flota · CASO_ID `C-33` · SEMILLA `9535`

Trabajo Final del curso **Agentes de IA Multimodales e Ingeniería de IA** (Data Science
Research Perú · AI Engineer). Autor: César Romero. Video: `C-33_9535_romero.mp4`.
Repositorio: [cesardataviz/agente-multimodal-C-33](https://github.com/cesardataviz/agente-multimodal-C-33)
(privado hasta la calificación).

> **Estado: los seis hitos completados.** Queda grabar el video y exportar el informe a PDF.

**Documentos de la entrega:** [informe técnico](docs/informe.md) ([versión imprimible](docs/informe.html)) ·
[diagrama de arquitectura](docs/diagrama_arquitectura.md) ·
[fallas reales](docs/FALLAS.md) · [limitaciones](docs/LIMITACIONES.md) ·
[decisiones](DECISIONES.md) · [evidencias](EVIDENCIAS.md) · [uso de IA](USO_IA.md)

## El problema

**FlotaAndina** (empresa ficticia) opera buses interprovinciales. Antes de cada salida, el
**mecánico de patio** reporta por nota de voz lo que encuentra y adjunta una foto del
componente. Hoy nadie cruza ese reporte con la telemetría de la unidad ni con su ficha en el
taller, así que la decisión —**liberar a ruta, programar servicio o inmovilizar**— depende de
quién esté de turno.

El agente recibe **cuatro fuentes** y propone una decisión; cuando propone inmovilizar, se
detiene y pide aprobación al **jefe de taller**, porque el error cuesta en las dos
direcciones: inmovilizar de más obliga a reprogramar una ruta con pasajeros vendidos, e
inmovilizar de menos pone un bus con falla en carretera.

| Fuente | Qué es | Categoría |
|---|---|---|
| Nota de voz del mecánico (STT) | síntoma y urgencia | **percepción** (puede estar equivocada) |
| Foto del componente (visión) | evidencia visible externa | **percepción** (puede estar equivocada) |
| Telemetría de la unidad | temperatura, presión de aceite, vibración | **evidencia instrumental** (puede estar descalibrada) |
| Ficha en SQLite | órdenes abiertas, km, estado, ruta y pasajeros de hoy | **dato maestro** (tiene autoridad) |

De ahí sale una **inferencia** con confianza explícita, y solo después una **acción** con
efecto persistente, protegida por aprobación humana.

## Instalación

Requiere Python 3.12+. Con [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/cesardataviz/agente-multimodal-C-33.git
cd agente-multimodal-C-33
uv sync
cp .env.example .env     # completar con la clave propia
```

Sin uv, con pip y las mismas versiones fijadas (`requirements.txt` se genera desde
`uv.lock`):

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows;  source .venv/bin/activate en Linux/macOS
pip install -r requirements.txt
copy .env.example .env          # cp en Linux/macOS
```

En los comandos de abajo, quien use pip debe quitar el prefijo `uv run`.

## Configuración

Variables de entorno (ver `.env.example`). El `.env` está en `.gitignore`: **nunca** se
sube una credencial real al repositorio.

| Variable | Para qué | Desde |
|---|---|---|
| `OPENAI_API_KEY` | STT, visión, razonamiento y TTS | Hito 2 |
| `MODELO_STT`, `MODELO_VISION`, `MODELO_AGENTE`, `MODELO_TTS` | permiten cambiar de modelo sin tocar el código | Hito 2 |

## Ejecución

```bash
uv run python config_caso.py       # identidad del caso: CASO_ID, SEMILLA, fecha de referencia
uv run python escenario.py         # muestra el escenario que genera la semilla 9535
uv run python cargar_datos.py      # reconstruye data/flota.db desde el catálogo CSV + la semilla
uv run python generar_media.py --fixtures   # material de prueba sin API (gratis)

# caso base: las cuatro fuentes sobre la unidad B-14
uv run python main.py --unidad B-14 \
    --audio data/media/b14_temperatura.mp3 \
    --imagen data/media/b14_fuga_refrigerante.png
```

El material de percepción es sintético y se regenera con `generar_media.py`: `--audios`
(notas de voz con TTS), `--imagenes` (fotos del componente), `--fixtures` (archivos
inválidos y ruido, sin API). La percepción tiene caché por contenido, así que repetir un
caso no vuelve a pagar: el caso base pasa de ~18 s a ~3 ms.

`cargar_datos.py` **borra y reconstruye** las tablas. Se ejecuta a propósito, no al arrancar
el agente: desde el Hito 3 la base guarda las órdenes de trabajo que crea el agente, y
reconstruirla en cada ejecución borraría la evidencia del efecto persistente.

## Prueba principal

```bash
uv run pytest tests/ -q        # 60 pruebas, sin API
uv run python smoke_test.py
```

El smoke test verifica la instalación y **blinda la semilla**: comprueba que C-33/9535 sigue produciendo
los valores fijados en `docs/escenario_fijado.txt`. Si alguien reordena las llamadas al
generador aleatorio, la secuencia se corre y esta prueba falla de inmediato.

```bash
uv run python demo_tools.py      # recorrido por las tres tools
uv run python memoria.py         # expediente guardado por unidad
```

## El agente: quién decide qué

El agente **propone**; una política determinista **dispone**, y solo puede endurecer la
propuesta, nunca ablandarla.

| Al modelo se le pide | A las reglas en Python les toca |
|---|---|
| entender el reporte hablado del mecánico | comparar lecturas contra los umbrales del modelo |
| combinar evidencia heterogénea y explicarla | la orden de frenos abierta que obliga a inmovilizar |
| declarar su confianza | detectar contradicciones entre fuentes |
| redactar el mensaje hablado | escalar por reincidencia de la misma unidad |

Cinco reglas (`agente/politica.py`), cada una con su motivo escrito en la salida: el jefe
de taller no lee "el sistema dice que la inmovilice", sino *"orden OT-B-09-2 de FRENOS
abierta hace 13 días, marcada `inmoviliza_siempre` en el catálogo"*.

Las cuatro acciones posibles son `LIBERAR`, `PROGRAMAR`, `INMOVILIZAR` y `NO_DECIDIR`. La
última es la respuesta cuando dos fuentes se contradicen: el sistema no elige una y sigue,
registra la discrepancia y escala.

```bash
# contradicción: el mecánico y la foto dicen que está bien, el taller tiene una orden abierta
uv run python main.py --unidad B-23 --audio data/media/b23_lista.mp3 \
    --imagen data/media/b23_motor_limpio.png

# memoria: el mismo reporte decide distinto según haya o no antecedente del mismo día
uv run python main.py --unidad B-11 --audio data/media/b11_primera.mp3 --momento 2026-11-30T06:12:00
uv run python main.py --unidad B-11 --audio data/media/b11_segunda.mp3 --momento 2026-11-30T14:40:00
uv run python main.py --unidad B-11 --audio data/media/b11_segunda.mp3 --momento 2026-11-30T14:40:00 --sin-memoria
```

## Las tres tools

| Tool | Naturaleza | Qué devuelve |
|---|---|---|
| `consultar_unidad()` | lectura de **dato maestro**, base abierta en modo `ro` | estado operativo, mantenimiento, órdenes abiertas y asignación del día |
| `consultar_telemetria()` | lectura de **evidencia instrumental**, modo `ro` | últimas lecturas contra los umbrales del modelo, alertas y tendencia |
| `registrar_orden_trabajo()` | **acción con efecto persistente** | crea la orden y cambia el estado de la unidad, en una transacción |

La acción **no escribe nada sin una aprobación humana** (`FALTA_APROBACION`) y es
idempotente por `run_id`: reintentar la misma ejecución no crea una segunda orden. El
control está en la propia herramienta, no en la interfaz, porque es el último punto antes
del efecto. No existe ninguna tool que reciba SQL libre.

```bash
uv run python demo_tools.py --escribir   # muestra el efecto persistente con SQL antes/después
uv run python cargar_datos.py            # devuelve la base al escenario original
```

## Dónde actúa la semilla

Toda en [`escenario.py`](escenario.py), con un único `random.Random(9535)` y el orden de
llamadas fijado. Cuatro elementos (el enunciado exige tres):

| # | Elemento | Qué genera | Valor con 9535 |
|---|---|---|---|
| 1 | Telemetría | 3 lecturas por unidad: temperatura, presión de aceite, vibración | 30 lecturas; B-14 a 104.1 °C |
| 2 | Umbrales por modelo | temperatura crítica, presión mínima, vibración máxima | Scania 105.0 / 2.20 / 4.5 · Mercedes 98.0 / 2.00 / 6.5 |
| 3 | Mantenimiento | km desde el último servicio y órdenes de trabajo abiertas | 6 órdenes abiertas; B-05 y B-11 con servicio vencido |
| 4 | Asignación del día | ruta y pasajeros programados → criticidad | B-14 en R-05 con 38/48 pasajeros |

Los **datos** los sortea la semilla; las **reglas** que los interpretan
(`servicio_vencido`, `criticidad`, `alertas_telemetria`, `estado_operativo_inicial`) son
deterministas y viven en Python, nunca en el prompt.

## Estructura

```
config_caso.py         identidad del caso (CASO_ID, SEMILLA, fecha de referencia, rutas, modelos)
escenario.py           LA SEMILLA ACTÚA AQUÍ: 4 elementos + reglas de negocio deterministas
cargar_datos.py        catálogo CSV + escenario -> data/flota.db (dato maestro)
main.py                orquestador CLI
tools.py               las tres tools con contrato tipado y manejo de errores
agente/
  instrucciones.py     ficha del agente e instrucciones VERSIONADAS (agente-v2)
  esquemas.py          PropuestaAgente (el modelo) y DecisionFinal (la política)
  politica.py          reglas deterministas, discrepancias y cierres a NO_DECIDIR
  agente.py            arma el contexto, llama al modelo y aplica la política
memoria.py             expediente por unidad, con ventana de 24 h
hitl.py                la pausa: solicitar, aprobar, rechazar, timeout seguro
observabilidad.py      una línea JSON por evento, unidas por run_id
metricas.py            p95, tasas de error y de aprobación, costo
demo_tools.py          recorrido por las tools, con el efecto persistente verificado
generar_media.py       material de prueba sintético (voz, fotos, archivos inválidos)
smoke_test.py          prueba mínima sin API; blinda los valores de la semilla
tests/                 17 pruebas sobre una base temporal, sin proveedor
percepcion/
  esquemas.py          contratos tipados: toda percepción lleva confianza y error
  validaciones.py      formato, tamaño y contenido, antes de gastar una llamada
  stt.py               audio -> texto, con confianza derivada del propio modelo
  vision.py            imagen -> hallazgo, con prompt versionado (vision-v2)
  tts.py               respuesta hablada para el patio
  cache.py             caché por hash de contenido + modelo + versión del prompt
  cliente.py           único punto de creación del cliente y medición de etapas
data/catalogo/         modelos, unidades, rutas y tipos de falla (CSV, estable)
data/media/            audios e imágenes de prueba (sintéticos)
docs/                  escenario fijado, clasificación de reportes, diagrama e informe
evidencia/             salidas reales de cada hito
trazas/                ejecuciones.jsonl (Hito 5)
HITOS.md · EVIDENCIAS.md · DECISIONES.md · USO_IA.md
```

## Documentos

- [HITOS.md](HITOS.md) — avance por hito: qué se construyó, qué falló, qué aprendí.
- [DECISIONES.md](DECISIONES.md) — diario de decisiones (problema, alternativas, decisión, justificación, riesgo).
- [EVIDENCIAS.md](EVIDENCIAS.md) — índice de evidencias con su archivo.
- [USO_IA.md](USO_IA.md) — declaración de uso de herramientas de IA.
- [docs/clasificacion_reportes.md](docs/clasificacion_reportes.md) — los 10 reportes del escenario y qué fuente resuelve cada uno.

## Human in the Loop

Cuando la decisión es `INMOVILIZAR`, el orquestador **no escribe nada**: deja una solicitud
pendiente y termina. La decisión la toma una persona desde otro proceso, con el mismo
`run_id`, cuando pueda.

```bash
uv run python hitl.py pendientes
uv run python hitl.py ver <run_id>
uv run python hitl.py aprobar <run_id> --quien jefe_taller_turno_manana
uv run python hitl.py rechazar <run_id> --quien jefe_taller_turno_manana --comentario "..."
uv run python hitl.py vencer        # aplica la decisión por defecto a las vencidas
```

| Rama | Qué pasa en la base | Qué queda registrado |
|---|---|---|
| **Aprobada** | se crea la orden y la unidad pasa a `INMOVILIZADA` | quién aprobó, cuándo y cuánto esperó |
| **Rechazada** | **nada** | quién asumió el riesgo y con qué justificación |
| **Timeout** | la unidad pasa a `RETENIDA_PREVENTIVA` | que la aplicó `politica_por_defecto`, no una persona |

No responder no puede significar que el bus salga. Por eso el valor por defecto retiene; y
usa un estado distinto de `INMOVILIZADA` para que el turno siguiente sepa que nadie decidió.

## Observabilidad

Cada ejecución escribe una línea JSON en `trazas/ejecuciones.jsonl` con `run_id`, latencia
total y por etapa, las tools con sus argumentos y su resultado, errores, tokens y costo. El
resultado del HITL llega después como un evento aparte con el mismo `run_id`.

```bash
uv run python observabilidad.py   # últimos eventos, en una línea cada uno
uv run python metricas.py         # p95 por etapa, tasas de error y de aprobación, costo
```

## Datos y seguridad

Todos los datos son **sintéticos**: la empresa, las unidades (identificadores internos
`B-xx`, **no placas**) y las rutas. En `data/media/` no hay rostros, placas reales ni voces
de terceros. Ninguna credencial está en el repositorio.

## Checklist del enunciado

| Requisito | Dónde está |
|---|---|
| Multimodalidad con una fuente de audio o imagen | audio (STT) **y** foto (visión) en `percepcion/` |
| Tres fuentes participan en la decisión | cuatro: audio, foto, telemetría y dato maestro — [evidencia 17](EVIDENCIAS.md) |
| Dos tools: consulta y acción | tres, en `tools.py` |
| Dato estructurado consultado por una tool | `consultar_unidad()` sobre SQLite |
| Human in the Loop: aprobación y rechazo | `hitl.py`, tres ramas — [evidencias 25 a 27](EVIDENCIAS.md) |
| Memoria entre dos interacciones | `memoria.py`, con control `--sin-memoria` — [evidencia 21](EVIDENCIAS.md) |
| Observabilidad: total, dos etapas, tools, errores, HITL | `observabilidad.py` y `metricas.py` — [evidencias 28 y 29](EVIDENCIAS.md) |
| CASO_ID en README, informe, logs y video | cabecera impresa en cada ejecución |
| SEMILLA en tres elementos, visible en el código | cuatro, en `escenario.py`; blindados por `smoke_test.py` |
| Tres fallas reales con evidencia | siete, en [docs/FALLAS.md](docs/FALLAS.md) |
| Cinco pruebas adversariales | diez, en `pruebas_adversariales.py` |
| Caso contradictorio con política de autoridad | B-23 — [informe §8](docs/informe.md) |
| Diagrama con las cuatro categorías | [docs/diagrama_arquitectura.md](docs/diagrama_arquitectura.md) |
| README reproducible | este archivo + `smoke_test.py` |
| `.env.example` sin credenciales | sí; `.env` está en `.gitignore` |
| Declaración de uso de IA con caso incorrecto | [USO_IA.md](USO_IA.md), cuatro casos |
| Sección "¿listo para producción?" | [informe §10](docs/informe.md), las diez preguntas |
| Diario con cinco decisiones | veinte, en [DECISIONES.md](DECISIONES.md) |
| Sin datos personales ni confidenciales | identificadores internos `B-xx`, sin placas, rostros ni voces de terceros |
| Video ≤ 10 min con código, terminal y ejecución | **pendiente de grabar** |

## Video

`C-33_9535_romero.mp4` — *enlace no listado pendiente de publicar*.

## Cómo obtener `docs/informe.pdf`

```bash
uv run --with markdown python docs/informe_a_html.py
```

Genera [`docs/informe.html`](docs/informe.html) con estilos de impresión. Ábrelo en el
navegador, **Ctrl+P → Guardar como PDF**, activando *Gráficos de fondo* para que se vean
las tablas, y guárdalo como `docs/informe.pdf`. La librería `markdown` se instala solo
para esa ejecución: es una herramienta de entrega, no una dependencia del producto.
