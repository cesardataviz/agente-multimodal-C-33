# Agente multimodal de triaje de flota · CASO_ID `C-33` · SEMILLA `9535`

Trabajo Final del curso **Agentes de IA Multimodales e Ingeniería de IA** (Data Science
Research Perú · AI Engineer). Autor: César Romero. Video: `C-33_9535_romero.mp4`.

> **Estado: Hitos 1, 2 y 3 de 6 completados.** Hoy el sistema percibe (audio e imagen),
> consulta la telemetría y el dato maestro **por tool**, valida sus entradas, mide cada
> etapa y tiene una acción con efecto persistente que no se ejecuta sin aprobación humana.
> El agente que combina las cuatro fuentes (Hito 4), el Human in the Loop y la
> observabilidad completa (Hito 5) todavía no están.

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

Requiere [uv](https://docs.astral.sh/uv/) y Python 3.12+.

```bash
git clone <repositorio> && cd agente-multimodal-C-33
uv sync
cp .env.example .env     # completar con la clave propia (desde el Hito 2)
```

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
uv run python smoke_test.py
```

Verifica la instalación y **blinda la semilla**: comprueba que C-33/9535 sigue produciendo
los valores fijados en `docs/escenario_fijado.txt`. Si alguien reordena las llamadas al
generador aleatorio, la secuencia se corre y esta prueba falla de inmediato.

```bash
uv run pytest tests/ -v          # 17 pruebas de las tools, sin API
uv run python demo_tools.py      # recorrido por las tres tools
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

## Datos y seguridad

Todos los datos son **sintéticos**: la empresa, las unidades (identificadores internos
`B-xx`, **no placas**) y las rutas. En `data/media/` no hay rostros, placas reales ni voces
de terceros. Ninguna credencial está en el repositorio.
