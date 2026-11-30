"""Pruebas de la memoria: que se guarda, que se recupera y que se olvida."""

from __future__ import annotations

import pytest

from memoria import Interaccion, olvidar_todo, recordar, registrar, resumen_para_prompt


@pytest.fixture
def expediente(tmp_path):
    return tmp_path / "memoria.jsonl"


def interaccion(unidad: str, momento: str, accion: str = "PROGRAMAR") -> Interaccion:
    return Interaccion(
        run_id=f"run-{momento}",
        momento=momento,
        unidad_id=unidad,
        reporte="ruido al acelerar",
        inferencia="ruido sin confirmar por otras fuentes",
        severidad="MEDIA",
        accion=accion,
        confianza=0.6,
    )


def test_guarda_y_recupera_por_unidad(expediente):
    registrar(interaccion("B-11", "2026-11-30T06:12:00"), archivo=expediente)
    registrar(interaccion("B-14", "2026-11-30T07:00:00"), archivo=expediente)

    recuerdos = recordar("B-11", "2026-11-30T14:40:00", archivo=expediente)
    assert len(recuerdos) == 1
    assert recuerdos[0].unidad_id == "B-11"


def test_la_ventana_deja_fuera_lo_viejo(expediente):
    registrar(interaccion("B-11", "2026-11-28T06:12:00"), archivo=expediente)  # hace 2 dias
    registrar(interaccion("B-11", "2026-11-30T06:12:00"), archivo=expediente)

    recuerdos = recordar("B-11", "2026-11-30T14:40:00", archivo=expediente)
    assert [r.momento for r in recuerdos] == ["2026-11-30T06:12:00"]


def test_devuelve_lo_mas_reciente_primero(expediente):
    for momento in ["2026-11-30T06:12:00", "2026-11-30T09:30:00", "2026-11-30T12:00:00"]:
        registrar(interaccion("B-11", momento), archivo=expediente)

    recuerdos = recordar("B-11", "2026-11-30T14:40:00", archivo=expediente)
    assert recuerdos[0].momento == "2026-11-30T12:00:00"


def test_sin_expediente_no_falla(expediente):
    assert recordar("B-11", "2026-11-30T14:40:00", archivo=expediente) == []


def test_una_linea_corrupta_no_tumba_la_memoria(expediente):
    registrar(interaccion("B-11", "2026-11-30T06:12:00"), archivo=expediente)
    with expediente.open("a", encoding="utf-8") as salida:
        salida.write("esto no es json\n")
    registrar(interaccion("B-11", "2026-11-30T09:00:00"), archivo=expediente)

    assert len(recordar("B-11", "2026-11-30T14:40:00", archivo=expediente)) == 2


def test_el_resumen_del_prompt_es_corto(expediente):
    for hora in range(6, 13):
        registrar(interaccion("B-11", f"2026-11-30T{hora:02d}:00:00"), archivo=expediente)

    recuerdos = recordar("B-11", "2026-11-30T14:40:00", archivo=expediente)
    resumen = resumen_para_prompt(recuerdos)
    assert resumen.count("\n- ") == 3  # se inyectan a lo sumo 3 interacciones
    assert "PROGRAMAR" in resumen


def test_sin_antecedentes_el_resumen_lo_dice(expediente):
    assert "Sin reportes previos" in resumen_para_prompt([])


def test_olvidar_borra_el_expediente(expediente):
    registrar(interaccion("B-11", "2026-11-30T06:12:00"), archivo=expediente)
    assert olvidar_todo(archivo=expediente) == 1
    assert recordar("B-11", "2026-11-30T14:40:00", archivo=expediente) == []
