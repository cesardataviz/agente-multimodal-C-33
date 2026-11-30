"""generar_media.py — material de prueba para la capa de percepcion.

Todo el material es SINTETICO y reproducible, por tres razones:

1. **Privacidad:** no hay voces de terceros, ni rostros, ni placas reales. Las notas de voz
   las dice un modelo de TTS y las fotos las genera un modelo de imagen.
2. **Reproducibilidad:** el evaluador puede regenerar el material con un comando.
3. **Costo:** se genera una vez y queda en `data/media/`; la percepcion ademas tiene cache.

Los textos de las notas de voz corresponden a los reportes de
`docs/clasificacion_reportes.md`, que ya estan atados al escenario de la semilla 9535.

    uv run python generar_media.py --fixtures     # gratis, sin API
    uv run python generar_media.py --audios       # TTS (centavos)
    uv run python generar_media.py --imagenes     # modelo de imagen (centavos)
    uv run python generar_media.py --todo
"""

from __future__ import annotations

import argparse
import base64
import math
import random
import struct
import wave
from pathlib import Path

from config_caso import DIR_MEDIA, SEMILLA, encabezado_ejecucion
from percepcion.cliente import obtener_cliente
from percepcion.tts import hablar

import os

# El modelo de imagen solo se usa para generar material de prueba, no es parte del
# producto: por eso se elige el mas economico disponible en la cuenta y es configurable.
MODELO_IMAGEN = os.getenv("MODELO_IMAGEN", "gpt-image-1-mini")

# --- notas de voz del mecanico de patio (reportes 1, 2, 3, 4 y 9) -------------
REPORTES = {
    "b14_temperatura": (
        "Jefe, soy Quispe del patio. La be catorce marco temperatura alta en la subida "
        "y boto vapor por el radiador. Le tome foto a la mancha que dejo en el piso, "
        "se ve clarito, como verdoso. Esta programada para Ica a las seis. "
        "Que hago, la mando o la paro.",
        "onyx",
    ),
    "b23_lista": (
        "Jefe, la be veintitres ya esta lista, el motor enfria bien, le tome foto al "
        "radiador y al piso, todo limpio y seco. La puedo mandar a Arequipa.",
        "echo",
    ),
    "b09_frenos": (
        "Jefe, la be cero nueve vibra fuerte y huele a quemado cuando freno bajando. "
        "Hoy le toca Huancayo Ayacucho y la verdad no me da confianza.",
        "onyx",
    ),
    "b07_sana": (
        "Jefe, revise la be cero siete antes de que salga a Cusco. No veo nada raro, "
        "niveles bien, no gotea, todo normal.",
        "echo",
    ),
    # Caso de MEMORIA: dos reportes de la misma unidad el mismo dia (reporte 8).
    "b16_primera": (
        "Jefe, a la be dieciseis se le apago el tablero un momento y vibra en la pista, "
        "pero jala bien. Le aviso por si acaso.",
        "onyx",
    ),
    "b16_segunda": (
        "Jefe, la be dieciseis otra vez. Se le volvio a apagar el tablero y ahora vibra "
        "mas fuerte. Es la segunda vez hoy.",
        "onyx",
    ),
    # Caso de DISCREPANCIA audio contra telemetria (reporte 6).
    "b21_normal": (
        "Jefe, la be veintiuno esta normal, la revise y no le veo nada. Me dicen que el "
        "sistema la esta marcando por aceite, pero yo no veo ninguna mancha.",
        "echo",
    ),
    "b18_primera": (
        "Jefe, la be dieciocho calienta un poco, nada grave, pero queria avisarle "
        "antes de que salga a Arequipa.",
        "onyx",
    ),
    "b18_segunda": (
        "Jefe, la be dieciocho volvio a calentar despues del viaje de la tarde y ahora "
        "suena la alarma del tablero. Es la segunda vez hoy.",
        "onyx",
    ),
}

# --- fotos del componente (reportes 1, 2 y 6) --------------------------------
# Restricciones en todos los prompts: sin personas, sin texto, sin placas.
IMAGENES = {
    "b14_fuga_refrigerante": (
        "Fotografia realista tomada con celular por un mecanico en el patio de una "
        "empresa de buses: charco de refrigerante verdoso brillante sobre piso de "
        "concreto gris, justo debajo del motor de un bus interprovincial. Se ve parte "
        "del chasis y del carter desde abajo. Luz de manana, sombra del vehiculo. "
        "Sin personas, sin texto, sin placas ni logotipos visibles."
    ),
    "b23_motor_limpio": (
        "Fotografia realista tomada con celular: compartimento del motor de un bus "
        "interprovincial limpio y seco, radiador y mangueras en buen estado, sin manchas "
        "ni fluidos, piso de concreto seco debajo. Taller iluminado. "
        "Sin personas, sin texto, sin placas ni logotipos visibles."
    ),
    # Nitida a proposito: lo ambiguo es el CONTENIDO, no la calidad de la foto. Asi el
    # filtro de calidad la deja pasar y la duda le toca al modelo de vision, que es lo
    # que se quiere probar. La version borrosa es otro caso (fixture b14_borrosa).
    "ambigua_charco": (
        "Fotografia nitida y bien iluminada tomada con celular en el patio de una empresa "
        "de buses: charco de liquido transparente e incoloro sobre piso de concreto gris, "
        "junto a la rueda trasera de un bus. El liquido no tiene color: podria ser agua de "
        "lluvia, condensado del aire acondicionado o un fluido del vehiculo. Enfoque claro, "
        "luz de mediodia. Sin personas, sin texto, sin placas ni logotipos visibles."
    ),
}


def generar_audios() -> list[str]:
    hechos = []
    for nombre, (texto, voz) in REPORTES.items():
        destino = DIR_MEDIA / f"{nombre}.mp3"
        resultado = hablar(texto, destino, voz=voz)
        estado = "ok" if resultado["ok"] else f"FALLO {resultado.get('error')}"
        print(f"  audio  {destino.name:<26} {estado} ({resultado.get('bytes', 0)} bytes)")
        if resultado["ok"]:
            hechos.append(str(destino))
    return hechos


def generar_imagenes(calidad: str = "low") -> list[str]:
    cliente = obtener_cliente()
    hechos = []
    for nombre, prompt in IMAGENES.items():
        destino = DIR_MEDIA / f"{nombre}.png"
        try:
            respuesta = cliente.images.generate(
                model=MODELO_IMAGEN, prompt=prompt, size="1024x1024", quality=calidad, n=1
            )
            destino.write_bytes(base64.b64decode(respuesta.data[0].b64_json))
            print(f"  imagen {destino.name:<26} ok ({destino.stat().st_size} bytes)")
            hechos.append(str(destino))
        except Exception as error:
            print(f"  imagen {destino.name:<26} FALLO {type(error).__name__}: {error}")
    return hechos


def generar_fixtures() -> list[str]:
    """Archivos invalidos para las pruebas adversariales. No requieren API."""
    from PIL import Image, ImageFilter

    DIR_MEDIA.mkdir(parents=True, exist_ok=True)
    hechos = []

    # 1. Un .txt renombrado a .jpg -> NO_SE_PUEDE_ABRIR
    falso_jpg = DIR_MEDIA / "invalido_texto.jpg"
    falso_jpg.write_text("esto no es una imagen, es texto plano\n", encoding="utf-8")
    hechos.append(str(falso_jpg))

    # 2. Un .txt renombrado a .wav -> NO_SE_PUEDE_ABRIR
    falso_wav = DIR_MEDIA / "invalido_texto.wav"
    falso_wav.write_text("tampoco es audio\n", encoding="utf-8")
    hechos.append(str(falso_wav))

    # 3. Imagen por debajo de la resolucion minima -> RESOLUCION_INSUFICIENTE
    chica = DIR_MEDIA / "invalido_chica.png"
    Image.new("RGB", (64, 48), (120, 120, 120)).save(chica)
    hechos.append(str(chica))

    # 4. Archivo vacio -> ARCHIVO_VACIO
    vacio = DIR_MEDIA / "invalido_vacio.jpg"
    vacio.write_bytes(b"")
    hechos.append(str(vacio))

    # 5. Extension no soportada -> EXTENSION_NO_SOPORTADA
    raro = DIR_MEDIA / "invalido_formato.bmp"
    Image.new("RGB", (400, 300), (10, 10, 10)).save(raro)
    hechos.append(str(raro))

    # 6. Ruido de taller sin voz -> SIN_HABLA_DETECTADA (reporte 10, unidad B-02)
    #    La semilla tambien alimenta el ruido: el archivo es identico en cada maquina.
    ruido = DIR_MEDIA / "b02_ruido_taller.wav"
    rng = random.Random(SEMILLA)
    frecuencia = 16000
    duracion = 4.0
    marcos = bytearray()
    for indice in range(int(frecuencia * duracion)):
        zumbido = 1800 * math.sin(2 * math.pi * 120 * indice / frecuencia)  # motor de fondo
        golpe = rng.gauss(0, 900)
        muestra = max(-32768, min(32767, int(zumbido + golpe)))
        marcos += struct.pack("<h", muestra)
    with wave.open(str(ruido), "wb") as onda:
        onda.setnchannels(1)
        onda.setsampwidth(2)
        onda.setframerate(frecuencia)
        onda.writeframes(bytes(marcos))
    hechos.append(str(ruido))

    # 7. Version borrosa de la foto del caso base -> CALIDAD_INSUFICIENTE
    original = DIR_MEDIA / "b14_fuga_refrigerante.png"
    if original.exists():
        borrosa = DIR_MEDIA / "b14_borrosa.png"
        with Image.open(original) as imagen:
            # radio 30 sobre 1024 px: queda por debajo de CALIDAD_MINIMA y el sistema
            # la rechaza ANTES de llamar al modelo (con radio 12 todavia pasaba el filtro)
            imagen.filter(ImageFilter.GaussianBlur(radius=30)).save(borrosa)
        hechos.append(str(borrosa))
    else:
        print("  (aviso) sin b14_fuga_refrigerante.png todavia: la borrosa se crea despues")

    for ruta in hechos:
        print(f"  fixture {Path(ruta).name}")
    return hechos


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera el material de prueba de percepcion")
    parser.add_argument("--audios", action="store_true", help="notas de voz con TTS")
    parser.add_argument("--imagenes", action="store_true", help="fotos con el modelo de imagen")
    parser.add_argument("--fixtures", action="store_true", help="archivos invalidos, sin API")
    parser.add_argument("--calidad", default="low", choices=["low", "medium", "high"])
    parser.add_argument("--todo", action="store_true")
    args = parser.parse_args()

    if not any([args.audios, args.imagenes, args.fixtures, args.todo]):
        parser.error("elige al menos --audios, --imagenes, --fixtures o --todo")

    print(encabezado_ejecucion())
    DIR_MEDIA.mkdir(parents=True, exist_ok=True)

    if args.audios or args.todo:
        print("\nNotas de voz (TTS):")
        generar_audios()
    if args.imagenes or args.todo:
        print(f"\nFotos del componente (modelo de imagen, calidad {args.calidad}):")
        generar_imagenes(args.calidad)
    if args.fixtures or args.todo:
        print("\nArchivos invalidos y ruido (sin API):")
        generar_fixtures()

    print(f"\nMaterial en {DIR_MEDIA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
