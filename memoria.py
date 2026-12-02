"""Memoria del sistema: el expediente de cada unidad entre interacciones.

MEMORIA NO ES ENTRENAMIENTO
Esto es lo que **mi aplicacion** guarda en disco y vuelve a inyectar en el prompt la
proxima vez. Lo controlo yo: puedo leerlo, editarlo, borrarlo o cambiar la ventana de
tiempo, y se ve en `data/memoria.jsonl`.

El entrenamiento del modelo es otra cosa: son los pesos que fijo el proveedor antes de que
yo existiera. Nada de lo que el agente "recuerda" los modifica.

Ejemplo propio, del caso C-33: a las 06:12 el mecanico reporta que la B-16 pierde el
tablero y vibra, y el sistema concluye PROGRAMAR. A las 14:40 el mismo mecanico vuelve a
reportarla. El agente "recuerda" el primer reporte **solo porque esta linea de JSONL se
vuelve a leer y se pega en el prompt**; si borro el archivo, el agente trata el segundo
reporte como si fuera el primero y la unidad sale a ruta. El modelo, en cambio, es
exactamente el mismo en las dos llamadas: no aprendio nada de la B-16 entre una y otra.

La memoria aqui no es decorativa: `politica.R5` la usa para subir la severidad y convertir
un PROGRAMAR en un INMOVILIZAR cuando el sintoma reaparece el mismo dia.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from config_caso import DIR_DATOS

ARCHIVO_MEMORIA = DIR_DATOS / "memoria.jsonl"
VENTANA_HORAS = 24


class Interaccion(BaseModel):
    """Una linea del expediente. Se guarda lo minimo para decidir, no la conversacion."""

    run_id: str
    momento: str
    unidad_id: str
    reporte: str = Field(default="", description="resumen del sintoma reportado")
    inferencia: str = ""
    tipo_falla: str | None = None
    severidad: str = "MEDIA"
    accion: str = "NO_DECIDIR"
    confianza: float = 0.0
    decision_humana: str | None = Field(
        default=None, description="se completa en el Hito 5: APROBADA / RECHAZADA / TIMEOUT"
    )


def _momento(valor: str | datetime | None = None) -> datetime:
    if isinstance(valor, datetime):
        return valor
    if valor:
        return datetime.fromisoformat(valor)
    return datetime.now()


def registrar(interaccion: Interaccion, archivo: Path | None = None) -> None:
    """Agrega una interaccion al expediente. Solo se agrega: nunca se reescribe el pasado."""
    destino = archivo or ARCHIVO_MEMORIA
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("a", encoding="utf-8") as salida:
        salida.write(interaccion.model_dump_json() + "\n")


def recordar(
    unidad_id: str,
    momento_actual: str | datetime | None = None,
    ventana_horas: int = VENTANA_HORAS,
    archivo: Path | None = None,
) -> list[Interaccion]:
    """Interacciones previas de ESA unidad dentro de la ventana, de la mas reciente a la mas vieja.

    La ventana existe porque un reporte de hace tres semanas no dice nada sobre el estado
    de hoy, y meterlo en el prompt solo agrega ruido y tokens.
    """
    origen = archivo or ARCHIVO_MEMORIA
    if not origen.exists():
        return []

    ahora = _momento(momento_actual)
    limite = ahora - timedelta(hours=ventana_horas)
    encontradas: list[Interaccion] = []

    # El archivo es append-only, asi que una misma interaccion puede aparecer dos veces:
    # una al decidir y otra cuando el jefe de taller responde (Hito 5). Gana la ultima.
    por_run: dict[str, Interaccion] = {}
    for linea in origen.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        try:
            interaccion = Interaccion(**json.loads(linea))
        except (json.JSONDecodeError, ValueError):
            continue  # una linea corrupta no debe tumbar el sistema
        if interaccion.unidad_id != unidad_id.upper():
            continue
        momento = _momento(interaccion.momento)
        if limite <= momento <= ahora:
            por_run[interaccion.run_id] = interaccion

    encontradas = list(por_run.values())
    return sorted(encontradas, key=lambda i: i.momento, reverse=True)


def buscar_por_run(run_id: str, archivo: Path | None = None) -> Interaccion | None:
    origen = archivo or ARCHIVO_MEMORIA
    if not origen.exists():
        return None
    encontrada = None
    for linea in origen.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        try:
            interaccion = Interaccion(**json.loads(linea))
        except (json.JSONDecodeError, ValueError):
            continue
        if interaccion.run_id == run_id:
            encontrada = interaccion
    return encontrada


def anotar_decision_humana(
    run_id: str, decision: str, archivo: Path | None = None
) -> Interaccion | None:
    """Agrega al expediente lo que decidio el jefe de taller sobre esa ejecucion.

    No se reescribe la linea original: se agrega una version actualizada. El archivo
    conserva asi el momento en que se decidio y el momento en que un humano respondio,
    que es lo que se quiere poder auditar.
    """
    interaccion = buscar_por_run(run_id, archivo)
    if interaccion is None:
        return None
    interaccion.decision_humana = decision
    registrar(interaccion, archivo)
    return interaccion


def resumen_para_prompt(antecedentes: list[Interaccion]) -> str:
    """Lo que se inyecta en el prompt. Corto a proposito: es contexto, no un historial."""
    if not antecedentes:
        return "Sin reportes previos de esta unidad en las ultimas 24 horas."
    lineas = [f"Reportes previos de esta unidad en las ultimas {VENTANA_HORAS} horas:"]
    for interaccion in antecedentes[:3]:
        humana = f", el jefe de taller {interaccion.decision_humana}" if interaccion.decision_humana else ""
        lineas.append(
            f"- {interaccion.momento} | {interaccion.reporte or 'sin reporte'} -> "
            f"{interaccion.accion} ({interaccion.severidad}, confianza "
            f"{interaccion.confianza}){humana}. {interaccion.inferencia}"
        )
    return "\n".join(lineas)


def olvidar_todo(archivo: Path | None = None) -> int:
    """Borra el expediente completo. Existe para poder demostrar que la memoria importa."""
    destino = archivo or ARCHIVO_MEMORIA
    if not destino.exists():
        return 0
    lineas = len([l for l in destino.read_text(encoding="utf-8").splitlines() if l.strip()])
    destino.unlink()
    return lineas


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--olvidar":
        print(f"expediente borrado: {olvidar_todo()} interacciones")
    elif ARCHIVO_MEMORIA.exists():
        print(f"Expediente en {ARCHIVO_MEMORIA}")
        for linea in ARCHIVO_MEMORIA.read_text(encoding="utf-8").splitlines():
            if linea.strip():
                i = Interaccion(**json.loads(linea))
                print(
                    f"  {i.momento} {i.unidad_id} {i.accion:<12} {i.severidad:<8} "
                    f"conf={i.confianza} run={i.run_id}"
                )
    else:
        print(f"todavia no hay expediente en {ARCHIVO_MEMORIA}")
