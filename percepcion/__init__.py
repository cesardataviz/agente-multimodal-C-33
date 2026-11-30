"""Capa de PERCEPCION del agente multimodal C-33.

Expone una sola funcion para el orquestador: `percibir()`. Devuelve un paquete
`Percepcion` con lo que se pudo leer, lo que falto y cuanta confianza merece el conjunto.

DEGRADACION CONTROLADA (requisito explicito de la rubrica): si falta o falla una fuente,
el sistema NO se detiene. Sigue con las que tiene, lo deja declarado en
`fuentes_faltantes` / `fuentes_con_error` y baja la confianza. Quien decide si eso alcanza
para actuar es el agente (Hito 4), y la accion sigue protegida por el humano (Hito 5).
"""

from __future__ import annotations

from percepcion.esquemas import (
    HallazgoVisual,
    LecturaVisualModelo,
    Percepcion,
    SenalesSTT,
    Transcripcion,
)
from percepcion.stt import transcribir
from percepcion.vision import analizar_imagen

__all__ = [
    "HallazgoVisual",
    "LecturaVisualModelo",
    "Percepcion",
    "SenalesSTT",
    "Transcripcion",
    "analizar_imagen",
    "percibir",
    "transcribir",
]

# Cuanto se castiga la confianza por cada fuente de percepcion ausente o fallida.
# Con las dos fuentes disponibles no hay castigo; con una, la confianza del conjunto
# baja un 30 % respecto de lo que diga esa unica fuente.
PENALIZACION_POR_FUENTE_PERDIDA = 0.70


def percibir(
    audio: str | None = None,
    imagen: str | None = None,
    usar_cache: bool = True,
) -> Percepcion:
    """Procesa las fuentes de percepcion disponibles y arma el paquete para el agente.

    Nota: `confianza_percepcion` solo mide la capa de percepcion (audio e imagen). La
    telemetria y el dato maestro no son percepcion y entran por tools (Hito 3).
    """
    paquete = Percepcion()

    if audio:
        paquete.audio = transcribir(audio, usar_cache=usar_cache)
        paquete.latencia_total_ms += paquete.audio.latencia_ms
        if paquete.audio.ok:
            paquete.fuentes_ok.append("audio")
        else:
            paquete.fuentes_con_error.append(f"audio:{paquete.audio.codigo_error}")
    else:
        paquete.fuentes_faltantes.append("audio")

    if imagen:
        paquete.imagen = analizar_imagen(imagen, usar_cache=usar_cache)
        paquete.latencia_total_ms += paquete.imagen.latencia_ms
        if paquete.imagen.ok:
            paquete.fuentes_ok.append("imagen")
        else:
            paquete.fuentes_con_error.append(f"imagen:{paquete.imagen.codigo_error}")
    else:
        paquete.fuentes_faltantes.append("imagen")

    confianzas: list[float] = []
    if paquete.audio and paquete.audio.ok:
        confianzas.append(paquete.audio.confianza)
    if paquete.imagen and paquete.imagen.ok:
        confianzas.append(paquete.imagen.confianza_ajustada)

    if confianzas:
        base = sum(confianzas) / len(confianzas)
        perdidas = 2 - len(confianzas)
        paquete.confianza_percepcion = round(
            base * (PENALIZACION_POR_FUENTE_PERDIDA**perdidas), 3
        )
    else:
        paquete.confianza_percepcion = 0.0

    paquete.degradado = len(paquete.fuentes_ok) < 2
    return paquete
