"""SALIDA · texto -> voz (TTS).

Por que el sistema habla: el mecanico esta en el patio, con las manos ocupadas y guantes
puestos. Leer una pantalla ahi es incomodo; escuchar la respuesta no.

El mismo modulo sirve para generar los audios sinteticos de prueba (`generar_media.py`):
la voz es de un modelo, no de una persona, asi que en `data/media/` no hay voces de
terceros ni datos personales.
"""

from __future__ import annotations

from pathlib import Path

from config_caso import MODELO_TTS
from percepcion.cliente import medir, obtener_cliente

VOZ_POR_DEFECTO = "onyx"
# Un texto largo cuesta mas y marea al operador: la respuesta hablada se recorta.
MAX_CARACTERES = 600


def hablar(
    texto: str,
    destino: str | Path,
    voz: str = VOZ_POR_DEFECTO,
    formato: str = "mp3",
) -> dict:
    """Genera el audio y devuelve metadatos (sin excepciones hacia el orquestador)."""
    salida = Path(destino)
    salida.parent.mkdir(parents=True, exist_ok=True)
    recortado = texto.strip()[:MAX_CARACTERES]

    try:
        cliente = obtener_cliente()
        with medir() as marca:
            respuesta = cliente.audio.speech.create(
                model=MODELO_TTS,
                voice=voz,
                input=recortado,
                response_format=formato,
            )
            salida.write_bytes(respuesta.read())
    except Exception as error:
        return {
            "ok": False,
            "archivo": str(salida),
            "codigo_error": "FALLO_TTS",
            "error": f"{type(error).__name__}: {error}",
            "latencia_ms": 0,
        }

    return {
        "ok": True,
        "archivo": str(salida),
        "voz": voz,
        "caracteres": len(recortado),
        "bytes": salida.stat().st_size,
        "latencia_ms": marca["ms"],
    }
