"""El agente multimodal: fusiona las cuatro fuentes y produce el informe tecnico.

El flujo es siempre el mismo y esta a la vista:

    contexto (4 fuentes + memoria)  ->  MODELO  ->  PropuestaAgente
                                                      |
                                      POLITICA determinista (agente/politica.py)
                                                      |
                                                 DecisionFinal
                                                      |
                                               InformeTecnico -> memoria y traza

El modelo nunca ve numeros que tenga que comparar: las alertas contra umbrales llegan ya
calculadas desde la tool. Tampoco ve la base de datos: solo lo que las tools le entregan.
"""

from __future__ import annotations

import os
from datetime import datetime

import config_caso
from agente.esquemas import InformeTecnico, PropuestaAgente
from agente.instrucciones import INSTRUCCIONES, VERSION_INSTRUCCIONES
from agente.politica import decidir
from memoria import Interaccion, recordar, registrar, resumen_para_prompt
from percepcion.cliente import FaltaCredencial, medir, obtener_cliente

# Tarifas de referencia para estimar el costo, en dolares por millon de tokens.
# Son configurables porque cambian con el tiempo y con el modelo: el numero que importa
# no es el absoluto, sino poder comparar ejecuciones entre si.
PRECIO_ENTRADA = float(os.getenv("PRECIO_ENTRADA_USD_MTOK", "0.25"))
PRECIO_SALIDA = float(os.getenv("PRECIO_SALIDA_USD_MTOK", "2.00"))


def _bloque_audio(percepcion) -> str:
    if percepcion.audio is None:
        return "REPORTE DEL MECANICO (audio): no se entrego audio en esta ejecucion."
    if not percepcion.audio.ok:
        return (
            f"REPORTE DEL MECANICO (audio): NO UTILIZABLE "
            f"[{percepcion.audio.codigo_error}] {percepcion.audio.error}"
        )
    return (
        f"REPORTE DEL MECANICO (audio, confianza de transcripcion "
        f"{percepcion.audio.confianza}):\n"
        f'"{percepcion.audio.texto}"'
    )


def _bloque_imagen(percepcion) -> str:
    if percepcion.imagen is None:
        return "FOTO DEL COMPONENTE: no se entrego imagen en esta ejecucion."
    if not percepcion.imagen.ok:
        return (
            f"FOTO DEL COMPONENTE: NO UTILIZABLE "
            f"[{percepcion.imagen.codigo_error}] {percepcion.imagen.error}"
        )
    imagen = percepcion.imagen
    evidencia = "\n".join(f"  - {hecho}" for hecho in imagen.evidencia_observada)
    return (
        f"FOTO DEL COMPONENTE (lectura de vision, confianza ajustada por calidad "
        f"{imagen.confianza_ajustada}):\n"
        f"  tipo de evidencia: {imagen.tipo_evidencia}\n"
        f"  componente: {imagen.componente}\n"
        f"  escena: {imagen.escena}\n"
        f"  descripcion: {imagen.descripcion}\n"
        f"{evidencia}\n"
        f"  alternativas descartadas: {imagen.alternativas_descartadas}"
    )


def _bloque_telemetria(telemetria) -> str:
    if not telemetria.ok:
        return (
            f"TELEMETRIA: NO DISPONIBLE [{telemetria.codigo_error}] {telemetria.error}"
        )
    u, um = telemetria.ultima, telemetria.umbrales
    return (
        f"TELEMETRIA (lectura de {u.momento}, tendencia de temperatura "
        f"{telemetria.tendencia_temp}):\n"
        f"  temperatura {u.temp_refrigerante_c} C (critica del modelo {um.temp_critica_c})\n"
        f"  presion de aceite {u.presion_aceite_bar} bar (minima {um.presion_min_bar})\n"
        f"  vibracion {u.vibracion_mm_s} mm/s (maxima {um.vibracion_max_mm_s})\n"
        f"  ALERTAS YA CALCULADAS (con la magnitud de la desviacion): "
        f"{'; '.join(telemetria.alertas) if telemetria.alertas else 'ninguna'}\n"
        f"  magnitud maxima: {telemetria.magnitud_maxima or 'sin alertas'} "
        f"(MARGINAL = justo en el borde, CLARA = desviacion neta, GRAVE = muy por encima)"
    )


def _bloque_ficha(ficha) -> str:
    ordenes = "\n".join(
        f"  - {o.orden_id} {o.tipo_falla} (sistema {o.sistema}, severidad base "
        f"{o.severidad_base}{', INMOVILIZA SIEMPRE' if o.inmoviliza_siempre else ''}), "
        f"abierta hace {o.dias_abierta} dias, origen {o.origen}"
        for o in ficha.ordenes_abiertas
    ) or "  - ninguna"
    asignacion = (
        f"  ruta {ficha.asignacion.ruta_id} {ficha.asignacion.origen}-{ficha.asignacion.destino} "
        f"({ficha.asignacion.km} km, perfil {ficha.asignacion.perfil}), salida "
        f"{ficha.asignacion.hora_salida}, {ficha.asignacion.pasajeros_programados} de "
        f"{ficha.asignacion.asientos} pasajeros, criticidad {ficha.asignacion.criticidad}"
        if ficha.asignacion
        else "  sin ruta asignada hoy"
    )
    return (
        f"FICHA OFICIAL DE LA UNIDAD {ficha.unidad_id} (DATO MAESTRO, tiene autoridad):\n"
        f"  {ficha.marca} {ficha.modelo} ({ficha.anio}), estado operativo "
        f"{ficha.estado_operativo}\n"
        f"  {ficha.km_desde_servicio} km desde el ultimo servicio, intervalo "
        f"{ficha.intervalo_servicio_km} km -> "
        f"{'VENCIDO' if ficha.servicio_vencido else 'al dia'}\n"
        f"  ordenes de trabajo abiertas:\n{ordenes}\n"
        f"  asignacion de hoy:\n{asignacion}"
    )


def construir_contexto(percepcion, telemetria, ficha, antecedentes) -> str:
    """El prompt completo de datos. Se guarda en la traza para poder auditar que vio."""
    return "\n\n".join(
        [
            _bloque_audio(percepcion),
            _bloque_imagen(percepcion),
            _bloque_telemetria(telemetria),
            _bloque_ficha(ficha),
            f"MEMORIA:\n{resumen_para_prompt(antecedentes)}",
            (
                "Estado de la percepcion: "
                f"{percepcion.resumen()}"
                + (
                    "\nATENCION: faltan fuentes de percepcion. Baja tu confianza y dilo en "
                    "la inferencia."
                    if percepcion.degradado
                    else ""
                )
            ),
        ]
    )


def analizar(
    unidad_id: str,
    percepcion,
    telemetria,
    ficha,
    run_id: str,
    momento: str | None = None,
    usar_memoria: bool = True,
    guardar_memoria: bool = True,
) -> tuple[InformeTecnico, str]:
    """Produce el informe tecnico de una unidad. Devuelve (informe, contexto enviado)."""
    momento = momento or datetime.now().isoformat(timespec="seconds")
    antecedentes = recordar(unidad_id, momento) if usar_memoria else []
    contexto = construir_contexto(percepcion, telemetria, ficha, antecedentes)

    fuentes_disponibles = list(percepcion.fuentes_ok)
    fuentes_ausentes = list(percepcion.fuentes_faltantes) + list(percepcion.fuentes_con_error)
    if telemetria.ok:
        fuentes_disponibles.append("telemetria")
    else:
        fuentes_ausentes.append(f"telemetria:{telemetria.codigo_error}")
    fuentes_disponibles.append("dato_maestro")
    if antecedentes:
        fuentes_disponibles.append("memoria")

    base = {
        "run_id": run_id,
        "caso_id": config_caso.CASO_ID,
        "semilla": config_caso.SEMILLA,
        "unidad_id": unidad_id,
        "momento": momento,
        "version_instrucciones": VERSION_INSTRUCCIONES,
        "fuentes_disponibles": fuentes_disponibles,
        "fuentes_ausentes": fuentes_ausentes,
    }

    propuesta: PropuestaAgente | None = None
    codigo_error = error = None
    latencia = tokens_entrada = tokens_salida = 0

    try:
        cliente = obtener_cliente()
        with medir() as marca:
            respuesta = cliente.responses.parse(
                model=config_caso.MODELO_AGENTE,
                instructions=INSTRUCCIONES,
                input=contexto,
                text_format=PropuestaAgente,
            )
        latencia = marca["ms"]
        propuesta = respuesta.output_parsed
        if getattr(respuesta, "usage", None):
            tokens_entrada = respuesta.usage.input_tokens or 0
            tokens_salida = respuesta.usage.output_tokens or 0
    except FaltaCredencial as fallo:
        codigo_error, error = "SIN_CREDENCIAL", str(fallo)
    except Exception as fallo:  # timeout, red, cuota, salida no parseable
        codigo_error, error = "FALLO_AGENTE", f"{type(fallo).__name__}: {fallo}"

    # La politica decide igual aunque el modelo haya fallado: las reglas duras no dependen
    # de el. Un agente caido degrada el sistema, no lo apaga.
    decision = decidir(propuesta, percepcion, telemetria, ficha, antecedentes)
    if codigo_error:
        decision.motivos.insert(0, f"AVISO · el agente no respondio [{codigo_error}]")

    costo = round(
        tokens_entrada / 1_000_000 * PRECIO_ENTRADA + tokens_salida / 1_000_000 * PRECIO_SALIDA,
        6,
    )

    informe = InformeTecnico(
        **base,
        propuesta=propuesta,
        decision=decision,
        latencia_agente_ms=latencia,
        tokens_entrada=tokens_entrada,
        tokens_salida=tokens_salida,
        costo_usd=costo,
        codigo_error=codigo_error,
        error=error,
    )

    if guardar_memoria:
        registrar(
            Interaccion(
                run_id=run_id,
                momento=momento,
                unidad_id=unidad_id,
                reporte=(
                    propuesta.lectura_audio.sintoma_principal
                    if propuesta and propuesta.lectura_audio.hay_reporte
                    else "sin reporte hablado utilizable"
                ),
                inferencia=propuesta.inferencia if propuesta else "sin inferencia del agente",
                tipo_falla=decision.tipo_falla,
                severidad=decision.severidad,
                accion=decision.accion,
                confianza=decision.confianza,
            )
        )

    return informe, contexto
