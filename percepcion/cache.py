"""Cache de percepcion en disco.

Transcribir el mismo audio o mirar la misma foto dos veces cuesta dinero y tiempo, y en
este proyecto el mismo caso base se ejecuta muchas veces (pruebas, ensayos del video).

La clave es el **contenido** del archivo (sha256), no su nombre: si renombro la foto se
reutiliza el resultado, y si edito el archivo se recalcula. Incluye el modelo y la version
del prompt, porque cambiar cualquiera de los dos cambia el resultado esperado.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from config_caso import DIR_DATOS

DIR_CACHE = DIR_DATOS / "cache"


def huella(ruta: Path, modelo: str, version_prompt: str = "-") -> str:
    digest = hashlib.sha256()
    digest.update(ruta.read_bytes())
    digest.update(modelo.encode())
    digest.update(version_prompt.encode())
    return digest.hexdigest()[:16]


def _archivo(fuente: str, clave: str) -> Path:
    return DIR_CACHE / f"{fuente}_{clave}.json"


def leer(fuente: str, clave: str) -> dict | None:
    archivo = _archivo(fuente, clave)
    if not archivo.exists():
        return None
    try:
        return json.loads(archivo.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        # Un cache corrupto no debe tumbar el sistema: se ignora y se recalcula.
        archivo.unlink(missing_ok=True)
        return None


def escribir(fuente: str, clave: str, datos: dict) -> None:
    DIR_CACHE.mkdir(parents=True, exist_ok=True)
    _archivo(fuente, clave).write_text(
        json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
