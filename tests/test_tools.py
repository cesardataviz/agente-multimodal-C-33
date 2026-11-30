"""Pruebas de las tools: contrato, errores y efecto persistente.

No usan la API de ningun proveedor: las tools son deterministas y se prueban de verdad.
"""

from __future__ import annotations

import sqlite3

import pytest

from tools import (
    Aprobacion,
    consultar_telemetria,
    consultar_unidad,
    registrar_orden_trabajo,
)

APROBADA = Aprobacion(
    aprobado=True, quien="jefe_taller_turno_manana", momento="2026-11-30T06:12"
)
RECHAZADA = Aprobacion(
    aprobado=False,
    quien="jefe_taller_turno_manana",
    momento="2026-11-30T06:12",
    comentario="la mando igual, llega tarde el reemplazo",
)


# --- consultar_unidad -------------------------------------------------------


def test_ficha_devuelve_dato_maestro(bd_temporal):
    ficha = consultar_unidad("B-14")
    assert ficha.ok
    assert ficha.marca == "Mercedes-Benz"
    assert ficha.estado_operativo == "OPERATIVA"
    assert ficha.km_desde_servicio == 16288
    assert ficha.servicio_vencido is False
    assert ficha.asignacion.ruta_id == "R-05"
    assert ficha.asignacion.pasajeros_programados == 38
    assert ficha.asignacion.criticidad == "MEDIA"


def test_ficha_acepta_minusculas_y_espacios(bd_temporal):
    assert consultar_unidad("  b-14 ").ok


def test_unidad_inexistente_no_devuelve_lista_vacia(bd_temporal):
    ficha = consultar_unidad("B-99")
    assert ficha.ok is False
    assert ficha.codigo_error == "UNIDAD_NO_EXISTE"
    assert ficha.unidad_id is None


def test_ordenes_abiertas_traen_el_catalogo_de_la_falla(bd_temporal):
    ficha = consultar_unidad("B-09")
    tipos = {orden.tipo_falla for orden in ficha.ordenes_abiertas}
    assert tipos == {"ELECTRICO", "FRENOS"}
    frenos = next(o for o in ficha.ordenes_abiertas if o.tipo_falla == "FRENOS")
    assert frenos.inmoviliza_siempre is True
    assert frenos.dias_abierta == 13  # abierta el 2026-11-17, hoy es 2026-11-30
    assert ficha.estado_operativo == "EN_OBSERVACION"


def test_consulta_no_puede_escribir(bd_temporal):
    """La base se abre en modo ro: una escritura por ese camino es imposible."""
    conexion = sqlite3.connect(f"file:{bd_temporal}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        conexion.execute("UPDATE unidades SET estado_operativo = 'X'")
    conexion.close()


# --- consultar_telemetria ---------------------------------------------------


def test_telemetria_compara_contra_los_umbrales_del_modelo(bd_temporal):
    estado = consultar_telemetria("B-14")
    assert estado.ok
    assert estado.ultima.temp_refrigerante_c == 104.1
    assert estado.umbrales.temp_critica_c == 98.0
    assert estado.en_alerta is True
    assert any("temperatura" in alerta for alerta in estado.alertas)
    assert len(estado.previas) == 2


def test_telemetria_sin_alerta_en_unidad_sana(bd_temporal):
    estado = consultar_telemetria("B-07")
    assert estado.ok
    assert estado.en_alerta is False
    assert estado.alertas == []


def test_no_existe_es_distinto_de_sin_datos(bd_temporal):
    """La leccion del Modulo 3: dos problemas distintos, dos codigos distintos."""
    inexistente = consultar_telemetria("B-99")
    assert inexistente.codigo_error == "UNIDAD_NO_EXISTE"

    conexion = sqlite3.connect(bd_temporal)
    conexion.execute("DELETE FROM telemetria WHERE unidad_id = 'B-07'")
    conexion.commit()
    conexion.close()

    sin_datos = consultar_telemetria("B-07")
    assert sin_datos.ok is False
    assert sin_datos.codigo_error == "SIN_TELEMETRIA"
    assert sin_datos.unidad_id == "B-07"  # la unidad si existe


# --- registrar_orden_trabajo ------------------------------------------------


def _ordenes_de(bd, unidad_id: str) -> list[tuple]:
    conexion = sqlite3.connect(bd)
    filas = conexion.execute(
        "SELECT orden_id, origen, run_id FROM ordenes_trabajo WHERE unidad_id = ?",
        (unidad_id,),
    ).fetchall()
    conexion.close()
    return filas


def _estado_de(bd, unidad_id: str) -> str:
    conexion = sqlite3.connect(bd)
    estado = conexion.execute(
        "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", (unidad_id,)
    ).fetchone()[0]
    conexion.close()
    return estado


def test_sin_aprobacion_no_escribe_nada(bd_temporal):
    resultado = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="prueba",
        run_id="run-sin-aprobacion",
    )
    assert resultado.ok is False
    assert resultado.codigo_error == "FALTA_APROBACION"
    assert _ordenes_de(bd_temporal, "B-14") == []
    assert _estado_de(bd_temporal, "B-14") == "OPERATIVA"


def test_rechazo_humano_no_escribe_nada(bd_temporal):
    resultado = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="prueba",
        run_id="run-rechazado",
        aprobacion=RECHAZADA,
    )
    assert resultado.ok is False
    assert resultado.codigo_error == "RECHAZADA_POR_HUMANO"
    assert "la mando igual" in resultado.error
    assert _ordenes_de(bd_temporal, "B-14") == []
    assert _estado_de(bd_temporal, "B-14") == "OPERATIVA"


def test_aprobada_produce_efecto_persistente(bd_temporal):
    resultado = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="104.1 C contra una critica de 98.0 y fuga de refrigerante en la foto",
        run_id="run-001",
        aprobacion=APROBADA,
    )
    assert resultado.ok
    assert resultado.orden_id == "OT-B-14-A1"
    assert resultado.estado_anterior == "OPERATIVA"
    assert resultado.estado_nuevo == "INMOVILIZADA"

    filas = _ordenes_de(bd_temporal, "B-14")
    assert filas == [("OT-B-14-A1", "AGENTE", "run-001")]
    assert _estado_de(bd_temporal, "B-14") == "INMOVILIZADA"

    # La orden nueva aparece en la ficha: el efecto es visible para el resto del sistema.
    ficha = consultar_unidad("B-14")
    assert [o.orden_id for o in ficha.ordenes_abiertas] == ["OT-B-14-A1"]
    assert ficha.estado_operativo == "INMOVILIZADA"


def test_idempotencia_por_run_id(bd_temporal):
    primera = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="prueba",
        run_id="run-002",
        aprobacion=APROBADA,
    )
    segunda = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="prueba",
        run_id="run-002",
        aprobacion=APROBADA,
    )
    assert primera.ya_existia is False
    assert segunda.ya_existia is True
    assert segunda.orden_id == primera.orden_id
    assert len(_ordenes_de(bd_temporal, "B-14")) == 1


def test_timeout_seguro_deja_la_unidad_retenida(bd_temporal):
    """La decision por defecto del HITL (Hito 5) usa esta misma tool con otro estado."""
    resultado = registrar_orden_trabajo(
        unidad_id="B-14",
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle="sin respuesta del jefe de taller dentro del plazo",
        run_id="run-timeout",
        aprobacion=Aprobacion(
            aprobado=True, quien="politica_por_defecto", momento="2026-11-30T06:27"
        ),
        nuevo_estado="RETENIDA_PREVENTIVA",
    )
    assert resultado.ok
    assert _estado_de(bd_temporal, "B-14") == "RETENIDA_PREVENTIVA"


@pytest.mark.parametrize(
    "campos, codigo",
    [
        ({"tipo_falla": "MOTOR_RARO"}, "TIPO_FALLA_INVALIDO"),
        ({"severidad": "URGENTISIMA"}, "SEVERIDAD_INVALIDA"),
        ({"nuevo_estado": "DESGUACE"}, "ESTADO_INVALIDO"),
        ({"unidad_id": "B-99"}, "UNIDAD_NO_EXISTE"),
    ],
)
def test_argumentos_invalidos(bd_temporal, campos, codigo):
    base = {
        "unidad_id": "B-14",
        "tipo_falla": "SOBRECALENTAMIENTO",
        "severidad": "ALTA",
        "detalle": "prueba",
        "run_id": "run-invalido",
        "aprobacion": APROBADA,
    }
    base.update(campos)
    resultado = registrar_orden_trabajo(**base)
    assert resultado.ok is False
    assert resultado.codigo_error == codigo
    assert _ordenes_de(bd_temporal, base["unidad_id"]) == []
