"""Pruebas de las metricas agregadas.

Se construye un archivo de trazas a mano para poder comprobar los numeros a ojo: si el
p95 o la tasa de aprobacion salen mal, el informe diria cosas falsas sobre el sistema.
"""

from __future__ import annotations

import json

import pytest

from metricas import calcular, percentil


@pytest.fixture
def trazas(tmp_path):
    archivo = tmp_path / "ejecuciones.jsonl"
    eventos = [
        {
            "tipo": "ejecucion",
            "run_id": "r1",
            "momento": "2026-12-01T06:14:00",
            "unidad_id": "B-14",
            "etapas": [
                {"nombre": "stt", "latencia_ms": 2000, "ok": True, "desde_cache": False},
                {"nombre": "agente", "latencia_ms": 10000, "ok": True, "desde_cache": False},
            ],
            "tools": [
                {"tool": "consultar_unidad", "argumentos": {"unidad_id": "B-14"}, "ok": True,
                 "latencia_ms": 1},
            ],
            "accion_propuesta": "PROGRAMAR",
            "accion_final": "INMOVILIZAR",
            "discrepancias": [],
            "latencia_total_ms": 12001,
            "errores": [],
            "tokens_entrada": 1000,
            "tokens_salida": 500,
            "costo_usd": 0.0012,
        },
        {
            "tipo": "ejecucion",
            "run_id": "r2",
            "momento": "2026-12-01T06:25:00",
            "unidad_id": "B-09",
            "etapas": [
                # Un acierto de cache no mide al proveedor y no debe entrar en el p95.
                {"nombre": "stt", "latencia_ms": 3, "ok": True, "desde_cache": True},
                {"nombre": "agente", "latencia_ms": 30000, "ok": False, "detalle": "FALLO_AGENTE"},
            ],
            "tools": [
                {"tool": "consultar_telemetria", "argumentos": {"unidad_id": "B-09"}, "ok": False,
                 "codigo_error": "SIN_TELEMETRIA", "latencia_ms": 1},
            ],
            "accion_propuesta": None,
            "accion_final": "INMOVILIZAR",
            "discrepancias": ["PERCEPCION_VS_DATO_MAESTRO"],
            "latencia_total_ms": 30004,
            "errores": ["agente:FALLO_AGENTE", "consultar_telemetria:SIN_TELEMETRIA"],
            "tokens_entrada": 0,
            "tokens_salida": 0,
            "costo_usd": 0.0,
        },
        {"tipo": "hitl", "run_id": "r1", "momento": "2026-12-01T06:14:00", "unidad_id": "B-14",
         "estado": "SOLICITADA"},
        {"tipo": "hitl", "run_id": "r1", "momento": "2026-12-01T06:21:00", "unidad_id": "B-14",
         "estado": "APROBADA", "quien": "jefe", "espera_min": 7.0},
        {"tipo": "hitl", "run_id": "r2", "momento": "2026-12-01T06:25:00", "unidad_id": "B-09",
         "estado": "SOLICITADA"},
    ]
    archivo.write_text(
        "\n".join(json.dumps(evento) for evento in eventos) + "\n", encoding="utf-8"
    )
    return archivo


def test_percentil_con_pocas_muestras():
    assert percentil([], 0.95) == 0.0
    assert percentil([5], 0.95) == 5
    assert percentil([1, 2, 3, 4, 10], 0.95) == 10


def test_cuenta_ejecuciones_y_latencias(trazas):
    m = calcular(trazas)
    assert m["ejecuciones"] == 2
    assert m["latencia_total_ms"]["max"] == 30004


def test_el_acierto_de_cache_no_entra_en_el_p95(trazas):
    m = calcular(trazas)
    # stt tiene dos etapas, pero una vino del cache: solo se promedia la real.
    assert m["latencia_por_etapa_ms"]["stt"]["n"] == 1
    assert m["latencia_por_etapa_ms"]["stt"]["p95"] == 2000
    assert m["aciertos_de_cache"] == {"stt": "1/2"}


def test_tasa_de_error_por_etapa_y_por_tool(trazas):
    m = calcular(trazas)
    assert m["tasa_de_error"]["ejecuciones_con_error"] == 1
    assert m["tasa_de_error"]["porcentaje"] == 50.0
    assert m["tasa_de_error"]["por_etapa"] == {"agente": 1}
    assert m["tasa_de_error"]["por_tool"] == {"consultar_telemetria:SIN_TELEMETRIA": 1}


def test_cuenta_cuando_la_politica_endurecio(trazas):
    m = calcular(trazas)
    assert m["veces_que_la_politica_endurecio"] == 1  # r1: PROGRAMAR -> INMOVILIZAR


def test_el_estado_del_hitl_es_el_ultimo_evento(trazas):
    """r1 fue aprobada y r2 sigue pendiente: contar eventos daria dos pendientes."""
    m = calcular(trazas)
    assert m["hitl"]["solicitudes"] == 2
    assert m["hitl"]["pendientes"] == 1
    assert m["hitl"]["resueltas"] == {"APROBADA": 1}
    assert m["hitl"]["tasa_de_aprobacion"] == 100.0


def test_costo_acumulado(trazas):
    m = calcular(trazas)
    assert m["costo"]["tokens_entrada"] == 1000
    assert m["costo"]["usd_total"] == 0.0012
    assert m["costo"]["usd_por_ejecucion"] == 0.0006


def test_sin_trazas_no_falla(tmp_path):
    m = calcular(tmp_path / "no_existe.jsonl")
    assert m["ejecuciones"] == 0
    assert m["hitl"]["tasa_de_aprobacion"] is None
