"""Pruebas de la politica determinista.

Son las pruebas mas importantes del proyecto: cubren las reglas que deciden si un bus sale
a ruta. No usan la API — la politica no depende del modelo, y justamente por eso se puede
probar de verdad.

La propuesta del agente se construye a mano para poder preguntar: "si el modelo dijera
esto, que haria el sistema?".
"""

from __future__ import annotations

import pytest

from agente.esquemas import Accion, LecturaAudio, PropuestaAgente, Severidad
from agente.politica import decidir, detectar_discrepancias
from memoria import Interaccion
from percepcion.esquemas import HallazgoVisual, Percepcion, SenalesSTT, Transcripcion
from tools import consultar_telemetria, consultar_unidad


def propuesta(
    accion: Accion = "LIBERAR",
    severidad: Severidad = "BAJA",
    confianza: float = 0.8,
    sugiere_falla: bool = True,
) -> PropuestaAgente:
    return PropuestaAgente(
        lectura_audio=LecturaAudio(
            hay_reporte=True,
            sintoma_principal="ruido al acelerar",
            sistema_implicado="motor",
            sugiere_falla=sugiere_falla,
            urgencia_percibida="MEDIA",
        ),
        inferencia="prueba",
        severidad_propuesta=severidad,
        accion_propuesta=accion,
        fuentes_que_sostienen=["audio"],
        confianza=confianza,
        mensaje_para_mecanico="prueba",
    )


def percepcion(tipo_visual: str | None = None, confianza: float = 0.8) -> Percepcion:
    paquete = Percepcion(confianza_percepcion=confianza)
    paquete.audio = Transcripcion(
        ok=True,
        texto="prueba",
        confianza=confianza,
        senales=SenalesSTT(prob_media=0.8, no_speech_max=0.0, segmentos=1),
    )
    paquete.fuentes_ok.append("audio")
    if tipo_visual:
        paquete.imagen = HallazgoVisual(
            ok=True,
            tipo_evidencia=tipo_visual,
            componente="motor",
            descripcion="prueba",
            confianza=0.8,
            calidad_imagen=0.6,
            confianza_ajustada=0.8,
            legible=True,
        )
        paquete.fuentes_ok.append("imagen")
    else:
        paquete.fuentes_faltantes.append("imagen")
        paquete.degradado = True
    return paquete


# --- R1 · la orden de frenos no es negociable -------------------------------


def test_r1_orden_critica_inmoviliza_aunque_el_agente_diga_liberar(bd_temporal):
    decision = decidir(
        propuesta(accion="LIBERAR", severidad="BAJA"),
        percepcion(),
        consultar_telemetria("B-09"),
        consultar_unidad("B-09"),
    )
    assert decision.accion == "INMOVILIZAR"
    assert decision.severidad == "CRITICA"
    assert decision.tipo_falla == "FRENOS"
    assert decision.requiere_aprobacion is True
    assert decision.modificada_por_politica is True
    assert any(motivo.startswith("R1") for motivo in decision.motivos)


# --- R2 · la magnitud de la alerta importa ----------------------------------


def test_r2_alerta_grave_inmoviliza(bd_temporal):
    telemetria = consultar_telemetria("B-14")
    assert telemetria.magnitud_maxima == "GRAVE"
    decision = decidir(
        propuesta(accion="LIBERAR"), percepcion(), telemetria, consultar_unidad("B-14")
    )
    assert decision.accion == "INMOVILIZAR"


def test_r2_alerta_marginal_no_inmoviliza(bd_temporal):
    telemetria = consultar_telemetria("B-18")
    assert telemetria.magnitud_maxima == "MARGINAL"
    # B-18 tiene ademas una orden de frenos abierta, asi que se mira solo el piso de R2
    # usando una unidad sin esa orden: B-16, con magnitud CLARA.
    decision = decidir(
        propuesta(accion="LIBERAR"),
        percepcion(),
        consultar_telemetria("B-16"),
        consultar_unidad("B-16"),
    )
    assert decision.accion == "PROGRAMAR"


# --- R3 · dos fuentes independientes coinciden ------------------------------


def test_r3_foto_y_telemetria_coinciden(bd_temporal):
    decision = decidir(
        propuesta(accion="PROGRAMAR"),
        percepcion(tipo_visual="FUGA_REFRIGERANTE"),
        consultar_telemetria("B-14"),
        consultar_unidad("B-14"),
    )
    assert decision.accion == "INMOVILIZAR"
    assert any(motivo.startswith("R3") for motivo in decision.motivos)


# --- R4 · dato maestro: servicio vencido ------------------------------------


def test_r4_servicio_vencido_programa(bd_temporal):
    ficha = consultar_unidad("B-11")
    assert ficha.servicio_vencido is True
    decision = decidir(
        propuesta(accion="LIBERAR"), percepcion(), consultar_telemetria("B-11"), ficha
    )
    assert decision.accion == "PROGRAMAR"
    assert any(motivo.startswith("R4") for motivo in decision.motivos)


# --- R5 · memoria: la reincidencia cambia la decision -----------------------


def test_r5_memoria_convierte_programar_en_inmovilizar(bd_temporal):
    antecedente = Interaccion(
        run_id="anterior",
        momento="2026-11-30T06:12:00",
        unidad_id="B-11",
        reporte="ruido al acelerar",
        inferencia="ruido sin confirmar",
        severidad="MEDIA",
        accion="PROGRAMAR",
        confianza=0.6,
    )
    argumentos = (
        propuesta(accion="PROGRAMAR", severidad="MEDIA"),
        percepcion(),
        consultar_telemetria("B-11"),
        consultar_unidad("B-11"),
    )
    sin_memoria = decidir(*argumentos)
    con_memoria = decidir(*argumentos, antecedentes=[antecedente])

    assert sin_memoria.accion == "PROGRAMAR"
    assert con_memoria.accion == "INMOVILIZAR"
    assert con_memoria.severidad == "ALTA"
    assert con_memoria.modificada_por_memoria is True
    assert any(motivo.startswith("R5") for motivo in con_memoria.motivos)


# --- Discrepancias -----------------------------------------------------------


def test_contradiccion_obligatoria_no_decide(bd_temporal):
    """B-23: percepcion y telemetria sanas, pero hay una orden abierta."""
    ficha = consultar_unidad("B-23")
    telemetria = consultar_telemetria("B-23")
    assert telemetria.en_alerta is False
    assert [o.tipo_falla for o in ficha.ordenes_abiertas] == ["SOBRECALENTAMIENTO"]

    percibido = percepcion(tipo_visual="SIN_HALLAZGO")
    discrepancias = detectar_discrepancias(
        propuesta(accion="LIBERAR", sugiere_falla=False), percibido, telemetria, ficha
    )
    assert [d.codigo for d in discrepancias] == ["PERCEPCION_VS_DATO_MAESTRO"]

    decision = decidir(
        propuesta(accion="LIBERAR", sugiere_falla=False), percibido, telemetria, ficha
    )
    assert decision.accion == "NO_DECIDIR"
    assert decision.requiere_aprobacion is False


def test_una_propuesta_dura_no_resuelve_la_contradiccion(bd_temporal):
    """Aunque el agente proponga inmovilizar, la contradiccion sigue sin resolverse."""
    decision = decidir(
        propuesta(accion="INMOVILIZAR", severidad="ALTA", sugiere_falla=False),
        percepcion(tipo_visual="SIN_HALLAZGO"),
        consultar_telemetria("B-23"),
        consultar_unidad("B-23"),
    )
    assert decision.accion == "NO_DECIDIR"


def test_la_discrepancia_no_rebaja_una_regla_dura(bd_temporal):
    """Con una orden de frenos abierta, la contradiccion se registra pero no ablanda nada."""
    decision = decidir(
        propuesta(accion="LIBERAR", sugiere_falla=False),
        percepcion(tipo_visual="SIN_HALLAZGO"),
        consultar_telemetria("B-09"),
        consultar_unidad("B-09"),
    )
    assert decision.accion == "INMOVILIZAR"
    assert decision.discrepancias  # queda registrada igual


def test_confianza_baja_no_libera(bd_temporal):
    decision = decidir(
        propuesta(accion="LIBERAR", confianza=0.2),
        percepcion(confianza=0.1),
        consultar_telemetria("B-07"),
        consultar_unidad("B-07"),
    )
    assert decision.accion == "NO_DECIDIR"
    assert any("CIERRE" in motivo for motivo in decision.motivos)


def test_unidad_sana_se_libera(bd_temporal):
    """El mecanico no reporta nada y ninguna fuente ve nada: liberar es la respuesta."""
    decision = decidir(
        propuesta(accion="LIBERAR", confianza=0.85, sugiere_falla=False),
        percepcion(tipo_visual="SIN_HALLAZGO", confianza=0.85),
        consultar_telemetria("B-07"),
        consultar_unidad("B-07"),
    )
    assert decision.accion == "LIBERAR"
    assert decision.requiere_aprobacion is False
    assert decision.discrepancias == []


def test_reporte_humano_sin_respaldo_se_escala(bd_temporal):
    """El mecanico reporta algo que ninguna otra fuente confirma.

    No se descarta su palabra —puede oir o oler algo que ningun sensor mide— pero tampoco
    alcanza para actuar: se escala para revision fisica.
    """
    decision = decidir(
        propuesta(accion="PROGRAMAR", confianza=0.8, sugiere_falla=True),
        percepcion(tipo_visual="SIN_HALLAZGO", confianza=0.85),
        consultar_telemetria("B-07"),
        consultar_unidad("B-07"),
    )
    assert decision.accion == "NO_DECIDIR"
    assert [d.codigo for d in decision.discrepancias] == ["AUDIO_SIN_RESPALDO"]


# --- Sin agente: las reglas siguen decidiendo -------------------------------


def test_sin_propuesta_del_agente_las_reglas_deciden(bd_temporal):
    decision = decidir(None, percepcion(), consultar_telemetria("B-09"), consultar_unidad("B-09"))
    assert decision.accion == "INMOVILIZAR"
    assert decision.motivos[0].startswith("sin propuesta")


@pytest.mark.parametrize(
    "unidad, esperado",
    [("B-09", "FRENOS"), ("B-14", "SOBRECALENTAMIENTO"), ("B-21", "FUGA_ACEITE")],
)
def test_tipo_de_falla_sale_del_catalogo(bd_temporal, unidad, esperado):
    decision = decidir(
        propuesta(), percepcion(), consultar_telemetria(unidad), consultar_unidad(unidad)
    )
    assert decision.tipo_falla == esperado
