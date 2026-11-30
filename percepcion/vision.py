"""PERCEPCION · imagen -> hallazgo visual.

Limites que el prompt impone al modelo de vision, a proposito:

1. Describe **solo lo observable**. No diagnostica la causa ni propone una accion: eso es
   del agente (inferencia) y del jefe de taller (accion).
2. Si la foto no permite concluir, debe decir `NO_INTERPRETABLE` con el motivo, en vez de
   adivinar. Una foto borrosa no es evidencia.
3. El catalogo de `tipo_evidencia` es cerrado: fuera de el, `FUERA_DE_DOMINIO`.
4. No recibe la placa, la telemetria ni el historial: si supiera que la telemetria marca
   sobrecalentamiento, describiria lo que "deberia" ver. La vision tiene que poder
   contradecir a las otras fuentes, y para eso no debe conocerlas.

La version del prompt entra en la clave del cache: cambiar el prompt invalida lo guardado.
"""

from __future__ import annotations

import base64
import mimetypes

from config_caso import MODELO_VISION
from percepcion.cache import escribir, huella, leer
from percepcion.cliente import FaltaCredencial, medir, obtener_cliente
from percepcion.esquemas import HallazgoVisual, LecturaVisualModelo
from percepcion.validaciones import CALIDAD_MINIMA, ErrorValidacion, validar_imagen

VERSION_PROMPT = "vision-v2"

# HISTORIAL DEL PROMPT (la version entra en la clave del cache)
#
# v1: "mira la foto y reporta lo que observas", con el catalogo de tipos de evidencia.
#     FALLO MEDIDO: clasifico FUGA_ACEITE con confianza 0.65-0.75 en un motor limpio y
#     seco, y tambien en un charco incoloro. Tres imagenes distintas, dos de ellas sin
#     fuga, misma categoria y casi la misma confianza. Ver DECISIONES.md · D9 y
#     evidencia/hito2_vision_v1_falso_positivo.txt.
# v2: obliga a describir la escena ANTES de clasificar, exige evidencia concreta para
#     afirmar una fuga, agrega FLUIDO_NO_IDENTIFICADO para el liquido que no se puede
#     identificar, y fija cuando la confianza debe ser baja.

INSTRUCCIONES = """\
Eres un inspector de mantenimiento de buses interprovinciales. Miras la foto que manda un
mecanico de patio y reportas UNICAMENTE lo observable.

Procedimiento obligatorio:
1. Primero describe la escena en `escena` de forma neutra, sin buscar fallas: que parte del
   vehiculo se ve, con que luz, en que estado general.
2. Recien despues clasifica en `tipo_evidencia`.

Reglas de clasificacion:
- Para afirmar FUGA_ACEITE o FUGA_REFRIGERANTE debes poder citar en `evidencia_observada`
  hechos visibles concretos: color del fluido, brillo, extension del charco o mancha, y de
  ser posible el punto de goteo. Si no puedes citarlos, NO es una fuga.
- Suciedad, hollin, grasa vieja y seca, plastico negro, mangueras oscuras y sombras NO son
  una fuga. Un motor usado se ve oscuro: eso por si solo no es evidencia de nada.
- Si hay liquido visible pero no puedes identificar cual es (incoloro, podria ser agua,
  condensado del aire acondicionado o un fluido del vehiculo), usa FLUIDO_NO_IDENTIFICADO
  y explica en `alternativas_descartadas` que no pudiste distinguirlo. Es una respuesta
  correcta, no una falla tuya.
- Si las superficies se ven secas y no hay un fluido claramente identificable, responde
  SIN_HALLAZGO aunque la zona se vea sucia o gastada.
- Si la foto esta borrosa, oscura o mal encuadrada, responde NO_INTERPRETABLE con
  legible = false y el motivo. Si no es parte de un vehiculo, FUERA_DE_DOMINIO.
- NO diagnostiques la causa, NO estimes gravedad y NO propongas ninguna accion: de eso se
  encarga otra parte del sistema, con datos que tu no tienes.

Sobre la confianza (0 a 1):
- 0.8 o mas solo si el fluido es inconfundible por color y hay acumulacion clara.
- 0.4 a 0.7 si ves un fluido pero el color o el origen son dudosos.
- menos de 0.4 si estas infiriendo mas de lo que la foto muestra.
En `alternativas_descartadas` di siempre que otra explicacion consideraste.
"""


def _a_data_url(ruta) -> str:
    tipo = mimetypes.guess_type(str(ruta))[0] or "image/jpeg"
    datos = base64.b64encode(ruta.read_bytes()).decode()
    return f"data:{tipo};base64,{datos}"


def factor_por_calidad(calidad: float) -> float:
    """Cuanto recorta la calidad de la foto a la confianza que declara el modelo.

    El modelo se autoevalua y tiende a ser optimista; la calidad se mide en Python sobre
    los pixeles. El factor nunca sube la confianza, solo la baja: con calidad 0.60 o mas
    no penaliza, y por debajo recorta de forma proporcional.
    """
    return round(min(1.0, 0.4 + calidad), 3)


def _ajustar(confianza_modelo: float, calidad: float) -> float:
    return round(max(0.0, min(1.0, confianza_modelo * factor_por_calidad(calidad))), 3)


def analizar_imagen(ruta: str, usar_cache: bool = True) -> HallazgoVisual:
    """Devuelve SIEMPRE un HallazgoVisual; los errores viajan dentro del objeto."""
    try:
        metadatos = validar_imagen(ruta)
    except ErrorValidacion as error:
        return HallazgoVisual(
            ok=False, archivo=ruta, codigo_error=error.codigo, error=error.mensaje
        )

    if metadatos.calidad < CALIDAD_MINIMA:
        # Se descarta ANTES de pagar la llamada: si no hay bordes ni contraste, no hay
        # nada que mirar. Es validacion de contenido, no de formato.
        return HallazgoVisual(
            ok=False,
            archivo=ruta,
            codigo_error="CALIDAD_INSUFICIENTE",
            error=f"calidad {metadatos.calidad} por debajo del minimo {CALIDAD_MINIMA}",
            calidad_imagen=metadatos.calidad,
            ancho=metadatos.ancho,
            alto=metadatos.alto,
            legible=False,
            motivo_no_legible="imagen sin nitidez ni contraste suficientes",
        )

    if usar_cache:
        with medir() as marca_cache:
            clave = huella(metadatos.ruta, MODELO_VISION, VERSION_PROMPT)
            guardado = leer("imagen", clave)
        if guardado:
            desde_cache = HallazgoVisual(**guardado)
            desde_cache.latencia_original_ms = desde_cache.latencia_ms
            desde_cache.latencia_ms = marca_cache["ms"]
            desde_cache.desde_cache = True
            return desde_cache
    else:
        clave = huella(metadatos.ruta, MODELO_VISION, VERSION_PROMPT)

    try:
        cliente = obtener_cliente()
    except FaltaCredencial as error:
        return HallazgoVisual(
            ok=False, archivo=ruta, codigo_error="SIN_CREDENCIAL", error=str(error)
        )

    try:
        with medir() as marca:
            respuesta = cliente.responses.parse(
                model=MODELO_VISION,
                instructions=INSTRUCCIONES,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "Reporta lo que ves en esta foto."},
                            {"type": "input_image", "image_url": _a_data_url(metadatos.ruta)},
                        ],
                    }
                ],
                text_format=LecturaVisualModelo,
            )
        lectura = respuesta.output_parsed
    except Exception as error:
        return HallazgoVisual(
            ok=False,
            archivo=ruta,
            codigo_error="FALLO_PROVEEDOR",
            error=f"{type(error).__name__}: {error}",
            calidad_imagen=metadatos.calidad,
            ancho=metadatos.ancho,
            alto=metadatos.alto,
        )

    if lectura is None:
        return HallazgoVisual(
            ok=False,
            archivo=ruta,
            codigo_error="SALIDA_NO_PARSEABLE",
            error="el modelo no devolvio una lectura estructurada",
            calidad_imagen=metadatos.calidad,
        )

    hallazgo = HallazgoVisual(
        ok=lectura.legible,
        archivo=ruta,
        componente=lectura.componente,
        escena=lectura.escena,
        tipo_evidencia=lectura.tipo_evidencia,
        descripcion=lectura.descripcion,
        evidencia_observada=lectura.evidencia_observada,
        alternativas_descartadas=lectura.alternativas_descartadas,
        confianza=round(lectura.confianza, 3),
        calidad_imagen=metadatos.calidad,
        factor_calidad=factor_por_calidad(metadatos.calidad),
        confianza_ajustada=_ajustar(lectura.confianza, metadatos.calidad),
        legible=lectura.legible,
        motivo_no_legible=lectura.motivo_no_legible,
        ancho=metadatos.ancho,
        alto=metadatos.alto,
        latencia_ms=marca["ms"],
    )
    if not hallazgo.ok and not hallazgo.codigo_error:
        hallazgo.codigo_error = "IMAGEN_NO_LEGIBLE"
        hallazgo.error = lectura.motivo_no_legible or "el modelo no pudo interpretar la foto"
    if usar_cache:
        escribir("imagen", clave, hallazgo.model_dump(exclude={"desde_cache"}))
    return hallazgo
