"""Validacion de las entradas de percepcion ANTES de gastar una llamada al modelo.

El enunciado pide validaciones de **formato, tamano y contenido**. Las tres estan aqui:

- formato  : extension soportada y archivo que de verdad se puede abrir
- tamano   : limite del proveedor (25 MB en audio) y resolucion minima util en imagen
- contenido: calidad de la imagen (nitidez y contraste) calculada sobre los pixeles

Validar antes tiene dos razones: una llamada a la API cuesta dinero y tarda, y un error
de formato detectado aqui produce un mensaje accionable ("extension no soportada") en vez
de un fallo opaco del proveedor.
"""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

EXTENSIONES_AUDIO = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".mp4", ".mpeg", ".flac"}
EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".webp"}

MAX_AUDIO_MB = 25.0        # limite de la API de transcripcion
MAX_IMAGEN_MB = 20.0
MAX_AUDIO_SEGUNDOS = 180.0  # una nota de voz de patio no deberia pasar de 3 minutos
MIN_LADO_PX = 200           # por debajo de esto no hay detalle que mirar
CALIDAD_MINIMA = 0.25       # proxy de nitidez; por debajo no se llama al modelo


class ErrorValidacion(Exception):
    """Error de entrada con codigo estable, para registrarlo en las trazas."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


@dataclass
class MetadatosAudio:
    ruta: Path
    bytes: int
    duracion_s: float | None  # solo .wav: se puede leer con la libreria estandar


@dataclass
class MetadatosImagen:
    ruta: Path
    bytes: int
    ancho: int
    alto: int
    formato: str
    calidad: float


def _comun(ruta_texto: str, extensiones: set[str], max_mb: float) -> tuple[Path, int]:
    ruta = Path(ruta_texto)
    if not ruta.exists():
        raise ErrorValidacion("NO_EXISTE", f"el archivo no existe: {ruta}")
    if not ruta.is_file():
        raise ErrorValidacion("NO_ES_ARCHIVO", f"la ruta no es un archivo: {ruta}")
    if ruta.suffix.lower() not in extensiones:
        raise ErrorValidacion(
            "EXTENSION_NO_SOPORTADA",
            f"extension {ruta.suffix or '(ninguna)'} no soportada; validas: "
            f"{', '.join(sorted(extensiones))}",
        )
    tamano = ruta.stat().st_size
    if tamano == 0:
        raise ErrorValidacion("ARCHIVO_VACIO", f"el archivo esta vacio: {ruta}")
    if tamano > max_mb * 1024 * 1024:
        raise ErrorValidacion(
            "DEMASIADO_GRANDE",
            f"{tamano / 1024 / 1024:.1f} MB supera el limite de {max_mb:.0f} MB",
        )
    return ruta, tamano


def validar_audio(ruta_texto: str) -> MetadatosAudio:
    ruta, tamano = _comun(ruta_texto, EXTENSIONES_AUDIO, MAX_AUDIO_MB)

    duracion: float | None = None
    if ruta.suffix.lower() == ".wav":
        # LIMITACION CONOCIDA: solo el .wav se puede inspeccionar con la libreria
        # estandar. En .m4a/.mp3 habria que agregar ffmpeg o mutagen, y preferi no
        # sumar una dependencia binaria que complique la reproducibilidad.
        try:
            with wave.open(str(ruta), "rb") as onda:
                marcos = onda.getnframes()
                frecuencia = onda.getframerate() or 1
                duracion = round(marcos / frecuencia, 2)
        except wave.Error as error:
            raise ErrorValidacion(
                "NO_SE_PUEDE_ABRIR", f"el archivo dice ser .wav pero no lo es: {error}"
            ) from error
        if duracion is not None and duracion > MAX_AUDIO_SEGUNDOS:
            raise ErrorValidacion(
                "DEMASIADO_LARGO",
                f"{duracion:.0f} s supera el maximo de {MAX_AUDIO_SEGUNDOS:.0f} s",
            )
        if duracion is not None and duracion < 0.3:
            raise ErrorValidacion("DEMASIADO_CORTO", f"{duracion:.2f} s: no hay nada que transcribir")

    return MetadatosAudio(ruta=ruta, bytes=tamano, duracion_s=duracion)


def calidad_imagen(imagen: Image.Image) -> float:
    """Proxy de nitidez y contraste, en 0..1, calculado en Python (no lo opina el modelo).

    Se pasa a gris, se detectan bordes y se mide su desviacion estandar: una foto
    desenfocada o muy oscura tiene pocos bordes marcados. Es una heuristica, no una
    medida fisica: sirve para distinguir "ilegible" de "legible", no para puntuar
    calidad fotografica.

    CALIBRACION (ver DECISIONES.md · D8). La primera version promediaba nitidez y
    contraste (0.7 y 0.3) y le daba 0.443 a una foto completamente desenfocada: el
    contraste entre el bus oscuro y el piso claro tapaba la falta de nitidez. Medido
    sobre el material de prueba:

        foto nitida del caso base      bordes 25.6  contraste 76.0  -> 0.640
        motor limpio                   bordes 19.4  contraste 61.7  -> 0.484
        misma foto desenfocada         bordes  8.2  contraste 67.0  -> 0.204
        charco con poca luz y movida   bordes  6.0  contraste 29.3  -> 0.118

    La nitidez ahora manda y el contraste solo la modula: sin bordes no hay informacion,
    por mucho contraste que haya.
    """
    gris = imagen.convert("L")
    bordes = gris.filter(ImageFilter.FIND_EDGES)
    desviacion = ImageStat.Stat(bordes).stddev[0]
    contraste = ImageStat.Stat(gris).stddev[0]
    nitidez = min(desviacion / 40.0, 1.0)
    rango = min(contraste / 60.0, 1.0)
    return round(nitidez * (0.6 + 0.4 * rango), 3)


def validar_imagen(ruta_texto: str) -> MetadatosImagen:
    ruta, tamano = _comun(ruta_texto, EXTENSIONES_IMAGEN, MAX_IMAGEN_MB)

    try:
        with Image.open(ruta) as imagen:
            imagen.load()  # fuerza la decodificacion: aqui cae un archivo corrupto
            ancho, alto = imagen.size
            formato = imagen.format or "?"
            calidad = calidad_imagen(imagen)
    except OSError as error:
        # Caso tipico: un .txt renombrado a .jpg, o un archivo truncado.
        raise ErrorValidacion(
            "NO_SE_PUEDE_ABRIR", f"no es una imagen valida o esta corrupta: {error}"
        ) from error

    if min(ancho, alto) < MIN_LADO_PX:
        raise ErrorValidacion(
            "RESOLUCION_INSUFICIENTE",
            f"{ancho}x{alto} px: el lado menor debe tener al menos {MIN_LADO_PX} px",
        )

    return MetadatosImagen(
        ruta=ruta,
        bytes=tamano,
        ancho=ancho,
        alto=alto,
        formato=formato,
        calidad=calidad,
    )
