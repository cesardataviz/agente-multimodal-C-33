"""PERCEPCION · audio -> texto (STT).

Decision de diseno: **transcribo antes de llamar al agente**, en vez de pasarle el audio
directo a un modelo multimodal. Cuesta una etapa mas, pero me permite (a) registrar y
revisar la transcripcion, (b) medir esa etapa por separado en la observabilidad y
(c) calcular una confianza. El riesgo asumido es que se pierde el tono y la urgencia de
la voz del mecanico, que un modelo de audio si captaria.

Por que `whisper-1` y no un modelo de transcripcion mas nuevo: whisper-1 devuelve
`verbose_json` con `avg_logprob` y `no_speech_prob` **por segmento**. Con eso la confianza
es una medida del modelo, no un numero que yo invento. Ver DECISIONES.md · D7.
"""

from __future__ import annotations

import math

from config_caso import MODELO_STT
from percepcion.cache import escribir, huella, leer
from percepcion.cliente import FaltaCredencial, medir, obtener_cliente
from percepcion.esquemas import SenalesSTT, Transcripcion
from percepcion.validaciones import ErrorValidacion, validar_audio

IDIOMA = "es"

# Umbrales de aceptacion de una transcripcion (ver DECISIONES.md · D10).
#
# Con ruido de taller sin voz, whisper NO devuelve texto vacio: **alucina** una frase
# plausible. Con el audio de prueba `b02_ruido_taller.wav` devolvio "Subtitulos realizados
# por la comunidad de Amara.org" (una frase frecuente en sus datos de entrenamiento).
# Comprobar `texto == ""` no alcanza; la senal que si lo detecta es `no_speech_prob`, que
# en ese audio llego a 0.808 mientras que en las notas de voz reales queda por debajo de
# 0.01. Una transcripcion por debajo de estos umbrales se marca como NO usable: puede
# quedar registrada en la traza, pero no entra como evidencia a la decision.
UMBRAL_NO_SPEECH = 0.60
UMBRAL_CONFIANZA = 0.30


def _confianza(segmentos: list[dict]) -> SenalesSTT:
    """Confianza derivada de las senales del modelo.

    `avg_logprob` es el logaritmo de la probabilidad media de los tokens del segmento:
    exp() lo devuelve a 0..1. `no_speech_prob` dice cuanto cree el modelo que ahi no hay
    voz. Un audio de ruido de taller da prob_media baja y no_speech alta.

    No es una probabilidad calibrada de "esto esta bien transcrito": es una senal util
    para decidir si vale la pena confiar en el texto. Se documenta como tal.
    """
    if not segmentos:
        return SenalesSTT(prob_media=0.0, no_speech_max=1.0, segmentos=0)
    probabilidades = [math.exp(float(s.get("avg_logprob", -5.0))) for s in segmentos]
    no_speech = [float(s.get("no_speech_prob", 0.0)) for s in segmentos]
    return SenalesSTT(
        prob_media=round(sum(probabilidades) / len(probabilidades), 3),
        no_speech_max=round(max(no_speech), 3),
        segmentos=len(segmentos),
    )


def _desde_senales(senales: SenalesSTT) -> float:
    return round(max(0.0, min(1.0, senales.prob_media * (1.0 - senales.no_speech_max))), 3)


def transcribir(ruta: str, usar_cache: bool = True) -> Transcripcion:
    """Devuelve SIEMPRE un objeto Transcripcion; los errores viajan dentro, no como excepcion.

    El orquestador necesita seguir funcionando con las fuentes que si tiene: una excepcion
    aqui romperia la degradacion controlada.
    """
    try:
        metadatos = validar_audio(ruta)
    except ErrorValidacion as error:
        return Transcripcion(
            ok=False, archivo=ruta, codigo_error=error.codigo, error=error.mensaje
        )

    if usar_cache:
        # Se mide el camino completo del cache (hash del archivo + lectura), porque eso
        # es lo que realmente cuesta esta etapa cuando hay acierto.
        with medir() as marca_cache:
            clave = huella(metadatos.ruta, MODELO_STT)
            guardado = leer("audio", clave)
        if guardado:
            desde_cache = Transcripcion(**guardado)
            desde_cache.latencia_original_ms = desde_cache.latencia_ms
            desde_cache.latencia_ms = marca_cache["ms"]
            desde_cache.desde_cache = True
            return desde_cache
    else:
        clave = huella(metadatos.ruta, MODELO_STT)

    try:
        cliente = obtener_cliente()
    except FaltaCredencial as error:
        return Transcripcion(
            ok=False, archivo=ruta, codigo_error="SIN_CREDENCIAL", error=str(error)
        )

    try:
        with medir() as marca, metadatos.ruta.open("rb") as archivo:
            respuesta = cliente.audio.transcriptions.create(
                model=MODELO_STT,
                file=archivo,
                language=IDIOMA,
                response_format="verbose_json",
            )
    except Exception as error:  # red, timeout, cuota, formato rechazado por el proveedor
        return Transcripcion(
            ok=False,
            archivo=ruta,
            codigo_error="FALLO_PROVEEDOR",
            error=f"{type(error).__name__}: {error}",
        )

    datos = respuesta.model_dump() if hasattr(respuesta, "model_dump") else dict(respuesta)
    texto = (datos.get("text") or "").strip()
    senales = _confianza(datos.get("segments") or [])

    if not texto:
        # Silencio o ruido sin voz: es un resultado valido del sistema, no un error tecnico,
        # pero NO sirve como evidencia. Caso adversarial del reporte 10 (B-02).
        return Transcripcion(
            ok=False,
            archivo=ruta,
            codigo_error="SIN_HABLA_DETECTADA",
            error="el audio no contiene habla reconocible",
            senales=senales,
            duracion_s=datos.get("duration") or metadatos.duracion_s,
            latencia_ms=marca["ms"],
        )

    duracion = datos.get("duration") or metadatos.duracion_s
    confianza = _desde_senales(senales)
    transcripcion = Transcripcion(
        ok=True,
        archivo=ruta,
        texto=texto,
        idioma=datos.get("language") or IDIOMA,
        duracion_s=round(float(duracion), 2) if duracion else None,
        confianza=confianza,
        senales=senales,
        latencia_ms=marca["ms"],
    )

    # El texto se conserva para la traza, pero deja de ser evidencia utilizable.
    if senales.no_speech_max >= UMBRAL_NO_SPEECH:
        transcripcion.ok = False
        transcripcion.codigo_error = "SIN_HABLA_DETECTADA"
        transcripcion.error = (
            f"no_speech {senales.no_speech_max} >= {UMBRAL_NO_SPEECH}: el audio no tiene "
            f"habla reconocible y el texto devuelto es probablemente una alucinacion"
        )
    elif confianza < UMBRAL_CONFIANZA:
        transcripcion.ok = False
        transcripcion.codigo_error = "CONFIANZA_INSUFICIENTE"
        transcripcion.error = (
            f"confianza {confianza} < {UMBRAL_CONFIANZA}: la transcripcion no es fiable"
        )

    if usar_cache:
        escribir("audio", clave, transcripcion.model_dump(exclude={"desde_cache"}))
    return transcripcion
