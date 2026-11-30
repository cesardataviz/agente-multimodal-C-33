"""Configuracion del caso C-33 (DSRP · Modulo 4 · Trabajo Final).

CASO_ID y SEMILLA son personales e intransferibles y deben aparecer en el README,
el informe, LOS LOGS DE CADA EJECUCION y el nombre del video.

Este modulo no genera el escenario: solo declara la identidad del caso y las rutas.
Quien usa la semilla para construir el escenario es `escenario.py`.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

# ---------------------------------------------------------------------------
# Identidad del caso (no modificar)
# ---------------------------------------------------------------------------

CASO_ID = "C-33"
SEMILLA = 9535
APELLIDO = "romero"
NOMBRE_VIDEO = f"{CASO_ID}_{SEMILLA}_{APELLIDO}.mp4"

# "Hoy" fijo del escenario: todo el sistema razona contra esta fecha para que las
# ejecuciones sean reproducibles (si usara date.today(), los km, las ordenes y las
# asignaciones cambiarian de un dia a otro y el video no se podria repetir).
FECHA_REFERENCIA = date(2026, 11, 30)  # lunes

# Empresa ficticia del escenario. No existe: los datos son sinteticos.
EMPRESA = "FlotaAndina"

# ---------------------------------------------------------------------------
# Rutas del proyecto
# ---------------------------------------------------------------------------

RAIZ = Path(__file__).resolve().parent
DIR_DATOS = RAIZ / "data"
DIR_CATALOGO = DIR_DATOS / "catalogo"
DIR_MEDIA = DIR_DATOS / "media"  # audios e imagenes de prueba (Hito 2)
DIR_TRAZAS = RAIZ / "trazas"
DIR_EVIDENCIA = RAIZ / "evidencia"

BD = DIR_DATOS / "flota.db"
TRAZAS_JSONL = DIR_TRAZAS / "ejecuciones.jsonl"

# ---------------------------------------------------------------------------
# Proveedores (se usan desde el Hito 2; la key NUNCA va en el codigo)
# ---------------------------------------------------------------------------

MODELO_STT = os.getenv("MODELO_STT", "whisper-1")
MODELO_VISION = os.getenv("MODELO_VISION", "gpt-5-mini")
MODELO_AGENTE = os.getenv("MODELO_AGENTE", "gpt-5-mini")
MODELO_TTS = os.getenv("MODELO_TTS", "gpt-4o-mini-tts")


def encabezado_ejecucion(run_id: str | None = None) -> str:
    """Linea que se imprime y se escribe en las trazas de CADA ejecucion."""
    # Solo ASCII: la consola de Windows (cp1252) rompe los caracteres tipograficos
    # y estas lineas se leen en el video y en las trazas.
    base = f"[{CASO_ID} | semilla {SEMILLA} | {FECHA_REFERENCIA.isoformat()}]"
    return f"{base} run_id={run_id}" if run_id else base


if __name__ == "__main__":
    print(encabezado_ejecucion())
    print(f"Empresa (ficticia) : {EMPRESA}")
    print(f"Fecha de referencia: {FECHA_REFERENCIA.isoformat()} ({FECHA_REFERENCIA.strftime('%A')})")
    print(f"Nombre del video   : {NOMBRE_VIDEO}")
    print(f"Base de datos      : {BD}")
    print(f"Catalogo CSV       : {DIR_CATALOGO}")
    print(f"Trazas             : {TRAZAS_JSONL}")
    print(f"Modelos            : stt={MODELO_STT} vision={MODELO_VISION} agente={MODELO_AGENTE} tts={MODELO_TTS}")
