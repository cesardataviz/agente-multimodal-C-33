"""Entorno de las pruebas.

Cada prueba corre contra una base **temporal** construida desde el catalogo CSV y la
semilla 9535. Nunca se toca `data/flota.db`, porque ahi viven las ordenes de trabajo que
el agente crea y que son evidencia de la entrega.

El truco es `monkeypatch.setattr(config_caso, "BD", ...)`: `tools.py` lee
`config_caso.BD` en cada llamada (no la importa por valor), asi que redirigir el modulo
redirige todas las tools.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import config_caso  # noqa: E402
from cargar_datos import construir_bd  # noqa: E402
from escenario import construir_escenario  # noqa: E402


@pytest.fixture
def bd_temporal(tmp_path, monkeypatch) -> Path:
    destino = tmp_path / "flota_prueba.db"
    construir_bd(construir_escenario(), destino=destino)
    monkeypatch.setattr(config_caso, "BD", destino)
    return destino


@pytest.fixture
def escenario():
    return construir_escenario()


@pytest.fixture
def entorno_hitl(tmp_path, monkeypatch, bd_temporal):
    """Aisla las trazas, el archivo de solicitudes y la memoria en una carpeta temporal.

    Sin esto las pruebas escribirian en las trazas reales, que son evidencia de la entrega.
    """
    import hitl
    import memoria
    import observabilidad

    trazas = tmp_path / "ejecuciones.jsonl"
    solicitudes = tmp_path / "hitl.jsonl"
    expediente = tmp_path / "memoria.jsonl"

    monkeypatch.setattr(config_caso, "TRAZAS_JSONL", trazas)
    monkeypatch.setattr(hitl, "ARCHIVO_HITL", solicitudes)
    monkeypatch.setattr(memoria, "ARCHIVO_MEMORIA", expediente)
    assert observabilidad  # se importa para que el monkeypatch de config_caso aplique
    return {"trazas": trazas, "solicitudes": solicitudes, "memoria": expediente, "bd": bd_temporal}
