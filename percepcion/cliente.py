"""Cliente del proveedor y medicion de tiempo.

Un unico punto de creacion del cliente: si manana se cambia de proveedor, se cambia aqui
y no en cada modulo (requisito de "proveedores reemplazables" de la rubrica).

La clave se lee del entorno o del `.env`; NUNCA esta en el codigo.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Iterator

from dotenv import load_dotenv
from openai import OpenAI

from config_caso import RAIZ

_cliente: OpenAI | None = None


class FaltaCredencial(RuntimeError):
    pass


def obtener_cliente() -> OpenAI:
    global _cliente
    if _cliente is None:
        load_dotenv(RAIZ / ".env")
        clave = os.getenv("OPENAI_API_KEY", "").strip()
        if not clave or clave.startswith("sk-ficticia"):
            raise FaltaCredencial(
                "falta OPENAI_API_KEY. Copia .env.example a .env y pon tu clave "
                "(nunca en el codigo ni en el repositorio)."
            )
        # timeout explicito: sin el, una red lenta cuelga el agente sin diagnostico
        _cliente = OpenAI(api_key=clave, timeout=60.0, max_retries=1)
    return _cliente


@contextmanager
def medir() -> Iterator[dict[str, int]]:
    """Mide una etapa en milisegundos. Es la base de la observabilidad del Hito 5."""
    marca = {"ms": 0}
    inicio = time.perf_counter()
    try:
        yield marca
    finally:
        marca["ms"] = int((time.perf_counter() - inicio) * 1000)
