"""Politica de decision: DETERMINISTA y auditable.

Aqui esta la frontera que pide el enunciado. El modelo propone una accion; este modulo
calcula la que vale, aplicando reglas escritas en Python. Las reglas solo pueden
**endurecer** la propuesta, nunca ablandarla: si el agente dice LIBERAR y hay una orden de
frenos abierta, la unidad se inmoviliza igual.

Por que asi: cada una de estas reglas cuesta dinero o seguridad, y todas son objetivas
(comparar fechas, leer un flag del catalogo, contar alertas). Un modelo probabilistico no
aporta nada en ellas y puede fallar de formas que no se pueden auditar.

Cada regla que interviene deja su motivo en `DecisionFinal.motivos`, en orden. Esa lista
es lo que se le muestra al jefe de taller: no "el sistema dice que la inmovilice", sino
"orden OT-B-09-2 de FRENOS abierta hace 13 dias, marcada inmoviliza_siempre en el catalogo".
"""

from __future__ import annotations

from agente.esquemas import (
    ORDEN_ACCION,
    ORDEN_SEVERIDAD,
    Accion,
    DecisionFinal,
    Discrepancia,
    PropuestaAgente,
    Severidad,
)

# Confianza por debajo de la cual no se libera una unidad aunque nada falle.
UMBRAL_CONFIANZA_LIBERAR = 0.45

# Ventana en la que un reporte anterior de la misma unidad cuenta como reincidencia.
VENTANA_MEMORIA_HORAS = 24

# La vision usa su propio vocabulario; el taller registra con el suyo. Esta tabla traduce.
# El catalogo del taller no tiene "fuga de refrigerante": una perdida de refrigerante se
# registra como SOBRECALENTAMIENTO, que es el sistema afectado. Es una simplificacion del
# escenario y esta anotada como limitacion.
MAPA_EVIDENCIA_FALLA = {
    "FUGA_ACEITE": "FUGA_ACEITE",
    "FUGA_REFRIGERANTE": "SOBRECALENTAMIENTO",
    "DESGASTE_NEUMATICO": "NEUMATICO",
    "CORREA_DANADA": "CORREA",
}

MAPA_SISTEMA_FALLA = {
    "motor": "SOBRECALENTAMIENTO",
    "frenos": "FRENOS",
    "rodaje": "NEUMATICO",
    "electrico": "ELECTRICO",
    "chasis": "VIBRACION",
}


def _mayor_accion(a: Accion, b: Accion) -> Accion:
    """Devuelve la mas dura de las dos. NO_DECIDIR se trata aparte, no es un nivel."""
    if a == "NO_DECIDIR":
        return b
    if b == "NO_DECIDIR":
        return a
    return a if ORDEN_ACCION[a] >= ORDEN_ACCION[b] else b


def _mayor_severidad(a: Severidad, b: Severidad) -> Severidad:
    return a if ORDEN_SEVERIDAD[a] >= ORDEN_SEVERIDAD[b] else b


def _subir_severidad(severidad: Severidad) -> Severidad:
    niveles = ["BAJA", "MEDIA", "ALTA", "CRITICA"]
    return niveles[min(ORDEN_SEVERIDAD[severidad] + 1, 3)]


# ---------------------------------------------------------------------------
# Deteccion de contradicciones entre fuentes
# ---------------------------------------------------------------------------


def detectar_discrepancias(propuesta, percepcion, telemetria, ficha) -> list[Discrepancia]:
    """Compara las fuentes entre si. Es una REGLA, no una opinion del modelo.

    Se detecta en Python porque el modelo tiene un sesgo natural a armar una historia
    coherente: tiende a explicar la contradiccion en vez de senalarla.
    """
    discrepancias: list[Discrepancia] = []

    vision_ok = percepcion.imagen is not None and percepcion.imagen.ok
    tipo_visual = percepcion.imagen.tipo_evidencia if vision_ok else None
    vision_ve_falla = tipo_visual in MAPA_EVIDENCIA_FALLA or tipo_visual == "DANO_ESTRUCTURAL"
    vision_ve_limpio = tipo_visual == "SIN_HALLAZGO"

    audio_ok = percepcion.audio is not None and percepcion.audio.ok
    audio_dice_falla = bool(
        propuesta and propuesta.lectura_audio.hay_reporte and propuesta.lectura_audio.sugiere_falla
    )
    audio_dice_normal = audio_ok and propuesta and not propuesta.lectura_audio.sugiere_falla

    en_alerta = bool(telemetria.ok and telemetria.en_alerta)
    abiertas = ficha.ordenes_abiertas

    # D1 · la percepcion no ve nada, pero el taller tiene una orden abierta.
    #      Este es el caso obligatorio de contradiccion del enunciado.
    if abiertas and (vision_ve_limpio or audio_dice_normal) and not en_alerta:
        detalle_ordenes = ", ".join(
            f"{o.orden_id} ({o.tipo_falla}, abierta hace {o.dias_abierta} dias)"
            for o in abiertas
        )
        discrepancias.append(
            Discrepancia(
                codigo="PERCEPCION_VS_DATO_MAESTRO",
                fuentes=["percepcion", "dato_maestro"],
                detalle=(
                    f"la percepcion no encuentra anomalias y la telemetria esta en rango, "
                    f"pero la unidad tiene orden(es) abierta(s): {detalle_ordenes}"
                ),
                autoridad=(
                    "manda el dato maestro: una foto limpia y una lectura normal no cierran "
                    "una orden de trabajo; eso solo lo hace el taller tras la reparacion"
                ),
            )
        )

    # D2 · la foto ve una falla que la telemetria no confirma, o al reves.
    if vision_ve_falla and telemetria.ok and not en_alerta:
        discrepancias.append(
            Discrepancia(
                codigo="IMAGEN_VS_TELEMETRIA",
                fuentes=["imagen", "telemetria"],
                detalle=(
                    f"la foto reporta {tipo_visual} pero las lecturas estan dentro de los "
                    f"umbrales del modelo"
                ),
                autoridad=(
                    "para lo visible por fuera manda la foto, porque la telemetria no mide "
                    "charcos ni desgaste; se registra la discrepancia en vez de descartarla"
                ),
            )
        )
    if vision_ve_limpio and en_alerta:
        discrepancias.append(
            Discrepancia(
                codigo="TELEMETRIA_VS_IMAGEN",
                fuentes=["telemetria", "imagen"],
                detalle=(
                    f"la foto no ve nada anormal pero la telemetria marca: "
                    f"{'; '.join(telemetria.alertas)}"
                ),
                autoridad=(
                    "manda la telemetria: la camara solo ve el exterior y la falla puede "
                    "estar dentro del motor"
                ),
            )
        )

    # D3 · el mecanico dice que esta bien, pero los sensores no.
    if audio_dice_normal and en_alerta:
        discrepancias.append(
            Discrepancia(
                codigo="AUDIO_VS_TELEMETRIA",
                fuentes=["audio", "telemetria"],
                detalle=(
                    f"el reporte no describe ninguna falla pero la telemetria marca: "
                    f"{'; '.join(telemetria.alertas)}"
                ),
                autoridad=(
                    "ninguna de las dos cierra el caso: el mecanico ve lo que la unidad hace "
                    "en marcha y el sensor mide una variable; la discrepancia se escala"
                ),
            )
        )

    # D4 · solo el reporte humano sostiene la falla.
    if audio_dice_falla and vision_ve_limpio and telemetria.ok and not en_alerta and not abiertas:
        discrepancias.append(
            Discrepancia(
                codigo="AUDIO_SIN_RESPALDO",
                fuentes=["audio"],
                detalle=(
                    "el mecanico reporta una anomalia que ni la foto ni la telemetria "
                    "confirman"
                ),
                autoridad=(
                    "el reporte humano no se descarta: puede percibir un ruido o un olor "
                    "que ningun sensor del escenario mide; se escala para revision fisica"
                ),
            )
        )

    return discrepancias


# ---------------------------------------------------------------------------
# Eleccion del tipo de falla (del catalogo del taller, nunca texto libre)
# ---------------------------------------------------------------------------


def elegir_tipo_falla(propuesta, percepcion, telemetria, ficha) -> str | None:
    """Traduce la evidencia al catalogo del taller. Si no se puede, devuelve None."""
    for orden in ficha.ordenes_abiertas:
        if orden.inmoviliza_siempre:
            return orden.tipo_falla

    if percepcion.imagen is not None and percepcion.imagen.ok:
        tipo = MAPA_EVIDENCIA_FALLA.get(percepcion.imagen.tipo_evidencia)
        if tipo:
            return tipo

    if telemetria.ok and telemetria.alertas:
        texto = " ".join(telemetria.alertas)
        if "temperatura" in texto:
            return "SOBRECALENTAMIENTO"
        if "vibracion" in texto:
            return "VIBRACION"
        if "presion" in texto:
            return "FUGA_ACEITE"

    if propuesta and propuesta.lectura_audio.hay_reporte:
        tipo = MAPA_SISTEMA_FALLA.get(propuesta.lectura_audio.sistema_implicado.lower())
        if tipo:
            return tipo

    if ficha.ordenes_abiertas:
        return ficha.ordenes_abiertas[0].tipo_falla
    return None


# ---------------------------------------------------------------------------
# Decision final
# ---------------------------------------------------------------------------


def decidir(
    propuesta: PropuestaAgente | None,
    percepcion,
    telemetria,
    ficha,
    antecedentes: list | None = None,
) -> DecisionFinal:
    """Calcula la accion que vale, partiendo de la propuesta del modelo."""
    antecedentes = antecedentes or []
    motivos: list[str] = []

    accion: Accion = propuesta.accion_propuesta if propuesta else "NO_DECIDIR"
    severidad: Severidad = propuesta.severidad_propuesta if propuesta else "MEDIA"
    accion_del_modelo, severidad_del_modelo = accion, severidad

    # `piso_reglas` es lo que obligan los HECHOS, sin contar la opinion del modelo. Se
    # lleva aparte porque una contradiccion entre fuentes no se puede tapar con que el
    # agente, por su cuenta, haya propuesto algo duro: si ninguna regla obliga a
    # inmovilizar y las fuentes no coinciden, el sistema no decide.
    piso_reglas: Accion = "LIBERAR"

    if propuesta:
        motivos.append(
            f"el agente propone {accion} con severidad {severidad} "
            f"(confianza {propuesta.confianza})"
        )
    else:
        motivos.append("sin propuesta del agente: se decide solo con reglas")

    # --- R1 · orden abierta de un sistema que inmoviliza siempre ------------
    for orden in ficha.ordenes_abiertas:
        if orden.inmoviliza_siempre:
            piso_reglas = _mayor_accion(piso_reglas, "INMOVILIZAR")
            severidad = _mayor_severidad(severidad, "CRITICA")
            motivos.append(
                f"R1 · orden {orden.orden_id} de {orden.tipo_falla} abierta hace "
                f"{orden.dias_abierta} dias; el catalogo la marca inmoviliza_siempre: "
                f"la unidad no sale, lo diga quien lo diga"
            )

    # --- R2 · telemetria fuera de umbral, segun CUANTO se pasa --------------
    if telemetria.ok and telemetria.en_alerta:
        if telemetria.magnitud_maxima == "GRAVE":
            piso_reglas = _mayor_accion(piso_reglas, "INMOVILIZAR")
            severidad = _mayor_severidad(severidad, "ALTA")
        else:
            piso_reglas = _mayor_accion(piso_reglas, "PROGRAMAR")
            severidad = _mayor_severidad(severidad, "MEDIA")
        motivos.append(
            f"R2 · telemetria fuera de umbral ({len(telemetria.alertas)}, magnitud maxima "
            f"{telemetria.magnitud_maxima}): {'; '.join(telemetria.alertas)}"
        )

    # --- R3 · la percepcion confirma lo que mide el sensor ------------------
    vision_ok = percepcion.imagen is not None and percepcion.imagen.ok
    if (
        vision_ok
        and percepcion.imagen.tipo_evidencia in MAPA_EVIDENCIA_FALLA
        and telemetria.ok
        and telemetria.en_alerta
    ):
        piso_reglas = _mayor_accion(piso_reglas, "INMOVILIZAR")
        severidad = _mayor_severidad(severidad, "ALTA")
        motivos.append(
            f"R3 · dos fuentes independientes coinciden: la foto muestra "
            f"{percepcion.imagen.tipo_evidencia} (confianza ajustada "
            f"{percepcion.imagen.confianza_ajustada}) y la telemetria esta en alerta"
        )

    # --- R4 · mantenimiento vencido (dato maestro) --------------------------
    if ficha.servicio_vencido:
        piso_reglas = _mayor_accion(piso_reglas, "PROGRAMAR")
        severidad = _mayor_severidad(severidad, "MEDIA")
        motivos.append(
            f"R4 · servicio vencido: {ficha.km_desde_servicio} km desde el ultimo, "
            f"intervalo {ficha.intervalo_servicio_km} km"
        )

    # --- R5 · memoria: reincidencia de la misma unidad ----------------------
    modificada_por_memoria = False
    if antecedentes:
        previo = antecedentes[0]
        severidad_anterior = severidad
        accion_anterior = _mayor_accion(piso_reglas, accion)
        severidad = _subir_severidad(severidad)
        if accion_anterior in ("LIBERAR", "PROGRAMAR"):
            piso_reglas = "INMOVILIZAR"
        accion = _mayor_accion(piso_reglas, accion)
        modificada_por_memoria = accion != accion_anterior or severidad != severidad_anterior
        motivos.append(
            f"R5 · memoria: {len(antecedentes)} reporte(s) de esta unidad en las ultimas "
            f"{VENTANA_MEMORIA_HORAS} h. El mas reciente ({previo.run_id}, {previo.momento}) "
            f"concluyo {previo.accion}/{previo.severidad}. Un sintoma que reaparece el mismo "
            f"dia no es un sintoma nuevo: severidad {severidad_anterior} -> {severidad}"
            + (f", accion {accion_anterior} -> {accion}" if accion != accion_anterior else "")
        )

    # --- Confianza ----------------------------------------------------------
    # Mide la INFERENCIA, no las reglas: R1 y R4 salen del dato maestro y no dependen de
    # cuanta confianza tenga el modelo en su lectura.
    confianza_modelo = propuesta.confianza if propuesta else 0.0
    confianza = round(0.6 * confianza_modelo + 0.4 * percepcion.confianza_percepcion, 3)

    # --- Discrepancias ------------------------------------------------------
    discrepancias = detectar_discrepancias(propuesta, percepcion, telemetria, ficha)
    if discrepancias:
        confianza = round(confianza * 0.6, 3)

    # --- Cierre: cuando NO se decide ---------------------------------------
    accion = _mayor_accion(piso_reglas, accion)

    if discrepancias and ORDEN_ACCION[piso_reglas] < ORDEN_ACCION["INMOVILIZAR"]:
        motivos.append(
            f"CIERRE · hay {len(discrepancias)} discrepancia(s) entre fuentes y ninguna regla "
            f"obliga a inmovilizar (piso de reglas: {piso_reglas}): el sistema NO decide, "
            f"registra la discrepancia y escala. La propuesta del agente ({accion_del_modelo}) "
            f"no alcanza para resolver una contradiccion entre fuentes"
        )
        accion = "NO_DECIDIR"
    elif accion == "LIBERAR" and confianza < UMBRAL_CONFIANZA_LIBERAR:
        motivos.append(
            f"CIERRE · liberar exige confianza >= {UMBRAL_CONFIANZA_LIBERAR} y hay "
            f"{confianza}: con evidencia debil no se libera una unidad, se escala"
        )
        accion = "NO_DECIDIR"

    tipo_falla = elegir_tipo_falla(propuesta, percepcion, telemetria, ficha)
    if accion == "INMOVILIZAR" and tipo_falla is None:
        motivos.append(
            "CIERRE · no se pudo clasificar la falla dentro del catalogo del taller: "
            "no se puede abrir una orden sin tipo, se escala"
        )
        accion = "NO_DECIDIR"

    return DecisionFinal(
        accion=accion,
        severidad=severidad,
        requiere_aprobacion=accion == "INMOVILIZAR",
        tipo_falla=tipo_falla,
        motivos=motivos,
        discrepancias=discrepancias,
        confianza=confianza,
        modificada_por_politica=(
            accion != accion_del_modelo or severidad != severidad_del_modelo
        ),
        modificada_por_memoria=modificada_por_memoria,
    )
