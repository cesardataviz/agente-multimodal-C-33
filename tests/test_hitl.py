"""Pruebas del Human in the Loop: las tres ramas y lo que cada una deja en la base.

Lo que se comprueba no es que el codigo corra, sino que **no escriba** cuando no debe.
Un control que no detiene la accion no es un control.
"""

from __future__ import annotations

import sqlite3

import pytest

import hitl
import memoria
from agente.esquemas import DecisionFinal, InformeTecnico
from observabilidad import leer
from tools import consultar_unidad

JEFE = "jefe_taller_turno_manana"


def informe_de(unidad_id: str, run_id: str, momento: str = "2026-12-01T06:14:00") -> InformeTecnico:
    return InformeTecnico(
        run_id=run_id,
        caso_id="C-33",
        semilla=9535,
        unidad_id=unidad_id,
        momento=momento,
        version_instrucciones="agente-v2",
        decision=DecisionFinal(
            accion="INMOVILIZAR",
            severidad="ALTA",
            requiere_aprobacion=True,
            tipo_falla="SOBRECALENTAMIENTO",
            motivos=["R2 - telemetria fuera de umbral"],
            confianza=0.84,
        ),
    )


def estado_unidad(bd, unidad_id: str) -> str:
    conexion = sqlite3.connect(bd)
    estado = conexion.execute(
        "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", (unidad_id,)
    ).fetchone()[0]
    conexion.close()
    return estado


def ordenes_agente(bd, unidad_id: str) -> list[tuple]:
    conexion = sqlite3.connect(bd)
    filas = conexion.execute(
        "SELECT orden_id, run_id FROM ordenes_trabajo WHERE unidad_id = ? AND origen = 'AGENTE'",
        (unidad_id,),
    ).fetchall()
    conexion.close()
    return filas


@pytest.fixture
def solicitud_pendiente(entorno_hitl):
    informe = informe_de("B-14", "run-hitl-1")
    solicitud = hitl.solicitar(informe, consultar_unidad("B-14"), archivo=entorno_hitl["solicitudes"])
    memoria.registrar(
        memoria.Interaccion(
            run_id=informe.run_id,
            momento=informe.momento,
            unidad_id="B-14",
            accion="INMOVILIZAR",
            severidad="ALTA",
        ),
        archivo=entorno_hitl["memoria"],
    )
    return solicitud, entorno_hitl


# --- la pausa ---------------------------------------------------------------


def test_solicitar_no_escribe_en_la_base(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    assert solicitud.estado == "SOLICITADA"
    assert estado_unidad(entorno["bd"], "B-14") == "OPERATIVA"
    assert ordenes_agente(entorno["bd"], "B-14") == []


def test_la_solicitud_guarda_lo_necesario_para_ejecutarla_despues(solicitud_pendiente):
    """Es el punto de retome: otro proceso debe poder completarla sin volver a razonar."""
    solicitud, _ = solicitud_pendiente
    assert solicitud.tipo_falla == "SOBRECALENTAMIENTO"
    assert solicitud.severidad == "ALTA"
    assert solicitud.pasajeros == 38
    assert solicitud.ruta.startswith("R-05")
    assert solicitud.vencimiento > solicitud.momento
    assert solicitud.motivos


def test_la_solicitud_se_lee_desde_otro_proceso(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    recuperada = hitl.buscar(solicitud.run_id, archivo=entorno["solicitudes"])
    assert recuperada is not None
    assert recuperada.unidad_id == "B-14"
    assert len(hitl.pendientes(archivo=entorno["solicitudes"])) == 1


# --- rama 1: aprobacion ------------------------------------------------------


def test_aprobar_produce_el_efecto_persistente(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    _, resultado = hitl.aprobar(
        solicitud.run_id, JEFE, "coincide con lo que vi", ahora="2026-12-01T06:21:00",
        archivo=entorno["solicitudes"],
    )
    assert resultado.ok
    assert estado_unidad(entorno["bd"], "B-14") == "INMOVILIZADA"
    assert ordenes_agente(entorno["bd"], "B-14") == [("OT-B-14-A1", "run-hitl-1")]
    assert hitl.buscar(solicitud.run_id, archivo=entorno["solicitudes"]).estado == "APROBADA"


def test_aprobar_dos_veces_no_duplica(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    hitl.aprobar(solicitud.run_id, JEFE, ahora="2026-12-01T06:21:00", archivo=entorno["solicitudes"])
    _, mensaje = hitl.aprobar(
        solicitud.run_id, "otro_jefe", ahora="2026-12-01T06:25:00", archivo=entorno["solicitudes"]
    )
    assert "ya estaba APROBADA" in mensaje
    assert len(ordenes_agente(entorno["bd"], "B-14")) == 1


# --- rama 2: rechazo ---------------------------------------------------------


def test_rechazar_no_escribe_nada(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    hitl.rechazar(
        solicitud.run_id, JEFE, "lo reviso yo ahora", ahora="2026-12-01T06:33:00",
        archivo=entorno["solicitudes"],
    )
    assert estado_unidad(entorno["bd"], "B-14") == "OPERATIVA"
    assert ordenes_agente(entorno["bd"], "B-14") == []
    assert hitl.buscar(solicitud.run_id, archivo=entorno["solicitudes"]).estado == "RECHAZADA"


def test_no_se_puede_aprobar_lo_ya_rechazado(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    hitl.rechazar(solicitud.run_id, JEFE, "no", ahora="2026-12-01T06:33:00", archivo=entorno["solicitudes"])
    _, mensaje = hitl.aprobar(
        solicitud.run_id, JEFE, ahora="2026-12-01T06:40:00", archivo=entorno["solicitudes"]
    )
    assert "ya estaba RECHAZADA" in mensaje
    assert ordenes_agente(entorno["bd"], "B-14") == []


# --- rama 3: timeout con decision por defecto segura -------------------------


def test_antes_del_vencimiento_no_pasa_nada(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    resueltas = hitl.aplicar_timeout(ahora="2026-12-01T06:20:00", archivo=entorno["solicitudes"])
    assert resueltas == []
    assert estado_unidad(entorno["bd"], "B-14") == "OPERATIVA"


def test_el_timeout_retiene_la_unidad_no_la_libera(solicitud_pendiente):
    solicitud, entorno = solicitud_pendiente
    resueltas = hitl.aplicar_timeout(ahora="2026-12-01T07:00:00", archivo=entorno["solicitudes"])

    assert len(resueltas) == 1
    assert estado_unidad(entorno["bd"], "B-14") == "RETENIDA_PREVENTIVA"
    assert hitl.buscar(solicitud.run_id, archivo=entorno["solicitudes"]).estado == "TIMEOUT"
    # El estado distingue "nadie contesto" de "el jefe de taller decidio".
    assert estado_unidad(entorno["bd"], "B-14") != "INMOVILIZADA"


# --- lo que queda registrado -------------------------------------------------


@pytest.mark.parametrize(
    "rama, estado_esperado",
    [("aprobar", "APROBADA"), ("rechazar", "RECHAZADA")],
)
def test_cada_rama_queda_en_las_trazas_y_en_la_memoria(solicitud_pendiente, rama, estado_esperado):
    solicitud, entorno = solicitud_pendiente
    if rama == "aprobar":
        hitl.aprobar(solicitud.run_id, JEFE, ahora="2026-12-01T06:21:00", archivo=entorno["solicitudes"])
    else:
        hitl.rechazar(
            solicitud.run_id, JEFE, "motivo", ahora="2026-12-01T06:21:00",
            archivo=entorno["solicitudes"],
        )

    eventos = [e for e in leer(entorno["trazas"]) if e.get("tipo") == "hitl"]
    assert [e["estado"] for e in eventos] == ["SOLICITADA", estado_esperado]
    assert eventos[-1]["quien"] == JEFE
    assert eventos[-1]["espera_min"] == 7.0

    recordada = memoria.buscar_por_run(solicitud.run_id, archivo=entorno["memoria"])
    assert recordada.decision_humana == estado_esperado
