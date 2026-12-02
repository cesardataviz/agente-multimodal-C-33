"""Human in the Loop: la pausa real antes de inmovilizar una unidad.

QUE SE PROTEGE
Inmovilizar un bus con ruta asignada cuesta dinero (hay pasajeros programados y hay que
reprogramar), y dejarlo salir con una falla real pone en riesgo a esos mismos pasajeros.
El error es caro en las dos direcciones y la evidencia es probabilistica: la decision la
toma el jefe de taller, no el agente.

DONDE SE INTERRUMPE
El orquestador termina su ejecucion cuando la decision es INMOVILIZAR: deja una solicitud
pendiente y no escribe nada. La aprobacion llega despues, desde **otro proceso** y
posiblemente horas mas tarde:

    uv run python main.py --unidad B-14 ...        -> deja la solicitud pendiente
    uv run python hitl.py pendientes
    uv run python hitl.py aprobar <run_id> --quien jefe_taller_turno_manana
    uv run python hitl.py rechazar <run_id> --quien ... --comentario "..."
    uv run python hitl.py vencer                   -> aplica la decision por defecto

Por eso la solicitud se guarda en disco con todo lo necesario para ejecutarla despues
(`data/hitl.jsonl`): es el punto de retome, el equivalente al checkpoint.

LAS TRES RAMAS
    APROBADA  -> se crea la orden y la unidad pasa a INMOVILIZADA (efecto persistente)
    RECHAZADA -> no se escribe nada; queda registrado quien asumio el riesgo y por que
    TIMEOUT   -> decision por defecto SEGURA: la unidad NO sale. Pasa a
                 RETENIDA_PREVENTIVA, un estado mas debil que INMOVILIZADA que obliga a
                 que una persona lo resuelva (ver DECISIONES · D18)

El `run_id` hace que aprobar dos veces no duplique nada: la tool es idempotente.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

import config_caso
import memoria
from observabilidad import EventoHITL, escribir
from tools import Aprobacion, registrar_orden_trabajo

ARCHIVO_HITL = config_caso.DIR_DATOS / "hitl.jsonl"
TIMEOUT_MIN = int(os.getenv("HITL_TIMEOUT_MIN", "15"))

# Estado al que lleva la decision por defecto cuando nadie responde.
ESTADO_POR_DEFECTO = "RETENIDA_PREVENTIVA"
QUIEN_POR_DEFECTO = "politica_por_defecto"


class Solicitud(BaseModel):
    """Todo lo necesario para ejecutar la accion despues, desde otro proceso."""

    run_id: str
    momento: str
    unidad_id: str
    accion: str
    severidad: str
    tipo_falla: str | None
    detalle: str
    motivos: list[str] = Field(default_factory=list)
    discrepancias: list[str] = Field(default_factory=list)
    confianza: float = 0.0
    ruta: str = ""
    pasajeros: int = 0
    criticidad: str = ""
    vencimiento: str = ""
    estado: str = "SOLICITADA"
    quien: str = ""
    comentario: str = ""
    resuelta_en: str | None = None


def _momento(valor: str | datetime | None = None) -> datetime:
    if isinstance(valor, datetime):
        return valor
    if valor:
        return datetime.fromisoformat(valor)
    return datetime.now()


def _guardar(solicitud: Solicitud, archivo: Path | None = None) -> None:
    destino = archivo or ARCHIVO_HITL
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("a", encoding="utf-8") as salida:
        salida.write(solicitud.model_dump_json() + "\n")


def _todas(archivo: Path | None = None) -> dict[str, Solicitud]:
    """Estado actual de cada solicitud: la ultima linea de cada `run_id` manda."""
    origen = archivo or ARCHIVO_HITL
    if not origen.exists():
        return {}
    estado: dict[str, Solicitud] = {}
    for linea in origen.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        try:
            solicitud = Solicitud(**json.loads(linea))
        except (json.JSONDecodeError, ValueError):
            continue
        estado[solicitud.run_id] = solicitud
    return estado


def buscar(run_id: str, archivo: Path | None = None) -> Solicitud | None:
    return _todas(archivo).get(run_id)


def pendientes(archivo: Path | None = None) -> list[Solicitud]:
    return [s for s in _todas(archivo).values() if s.estado == "SOLICITADA"]


# ---------------------------------------------------------------------------
# Solicitar: aqui se interrumpe el flujo
# ---------------------------------------------------------------------------


def solicitar(informe, ficha, archivo: Path | None = None) -> Solicitud:
    """Deja la solicitud pendiente. NO escribe en la base: esa es toda la gracia."""
    momento = _momento(informe.momento)
    solicitud = Solicitud(
        run_id=informe.run_id,
        momento=informe.momento,
        unidad_id=informe.unidad_id,
        accion=informe.decision.accion,
        severidad=informe.decision.severidad,
        tipo_falla=informe.decision.tipo_falla,
        detalle=(
            informe.propuesta.inferencia
            if informe.propuesta
            else "decision tomada solo con reglas, sin inferencia del agente"
        ),
        motivos=informe.decision.motivos,
        discrepancias=[d.codigo for d in informe.decision.discrepancias],
        confianza=informe.decision.confianza,
        ruta=(
            f"{ficha.asignacion.ruta_id} {ficha.asignacion.origen}-{ficha.asignacion.destino}"
            if ficha.asignacion
            else "sin ruta"
        ),
        pasajeros=ficha.asignacion.pasajeros_programados if ficha.asignacion else 0,
        criticidad=ficha.asignacion.criticidad if ficha.asignacion else "",
        vencimiento=(momento + timedelta(minutes=TIMEOUT_MIN)).isoformat(timespec="seconds"),
    )
    _guardar(solicitud, archivo)
    escribir(
        EventoHITL(
            run_id=solicitud.run_id,
            momento=solicitud.momento,
            unidad_id=solicitud.unidad_id,
            estado="SOLICITADA",
            accion=solicitud.accion,
        )
    )
    return solicitud


def resumen_para_humano(solicitud: Solicitud) -> str:
    """Lo que ve el jefe de taller. Los motivos, no solo la conclusion."""
    lineas = [
        f"SOLICITUD {solicitud.run_id} | unidad {solicitud.unidad_id} | "
        f"{solicitud.momento} (vence {solicitud.vencimiento})",
        f"  accion propuesta : {solicitud.accion} / severidad {solicitud.severidad} "
        f"(confianza {solicitud.confianza})",
        f"  tipo de falla    : {solicitud.tipo_falla or 'sin clasificar'}",
        f"  hoy              : {solicitud.ruta}, {solicitud.pasajeros} pasajeros, "
        f"criticidad {solicitud.criticidad}",
        f"  inferencia       : {solicitud.detalle}",
        "  motivos:",
    ]
    lineas += [f"    - {motivo}" for motivo in solicitud.motivos]
    if solicitud.discrepancias:
        lineas.append(f"  DISCREPANCIAS: {', '.join(solicitud.discrepancias)}")
    lineas.append(
        f"  si nadie responde antes de {solicitud.vencimiento}: la unidad pasa a "
        f"{ESTADO_POR_DEFECTO} (no sale a ruta)"
    )
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Resolver: las tres ramas
# ---------------------------------------------------------------------------


def _cerrar(
    solicitud: Solicitud,
    estado: str,
    quien: str,
    comentario: str,
    ahora: datetime,
    resultado=None,
    archivo: Path | None = None,
) -> Solicitud:
    solicitud.estado = estado
    solicitud.quien = quien
    solicitud.comentario = comentario
    solicitud.resuelta_en = ahora.isoformat(timespec="seconds")
    _guardar(solicitud, archivo)

    espera = round((ahora - _momento(solicitud.momento)).total_seconds() / 60, 1)
    escribir(
        EventoHITL(
            run_id=solicitud.run_id,
            momento=solicitud.resuelta_en,
            unidad_id=solicitud.unidad_id,
            estado=estado,
            quien=quien,
            comentario=comentario,
            espera_min=espera,
            accion=solicitud.accion,
            orden_id=getattr(resultado, "orden_id", None),
            estado_unidad=getattr(resultado, "estado_nuevo", None),
            efecto=getattr(resultado, "efecto", None)
            or ("no se escribio nada en la base" if resultado is None else None),
        )
    )
    memoria.anotar_decision_humana(solicitud.run_id, estado)
    return solicitud


def aprobar(
    run_id: str, quien: str, comentario: str = "", ahora=None, archivo: Path | None = None
):
    """El jefe de taller aprueba: se ejecuta la accion y queda el efecto persistente."""
    solicitud = buscar(run_id, archivo)
    if solicitud is None:
        return None, "no existe una solicitud con ese run_id"
    if solicitud.estado != "SOLICITADA":
        return solicitud, f"la solicitud ya estaba {solicitud.estado} (por {solicitud.quien})"

    resultado = registrar_orden_trabajo(
        unidad_id=solicitud.unidad_id,
        tipo_falla=solicitud.tipo_falla or "SOBRECALENTAMIENTO",
        severidad=solicitud.severidad,
        detalle=solicitud.detalle,
        run_id=solicitud.run_id,
        aprobacion=Aprobacion(
            aprobado=True,
            quien=quien,
            momento=_momento(ahora).isoformat(timespec="seconds"),
            comentario=comentario,
        ),
        nuevo_estado="INMOVILIZADA",
    )
    if not resultado.ok:
        return solicitud, f"la tool rechazo la escritura: [{resultado.codigo_error}] {resultado.error}"

    _cerrar(solicitud, "APROBADA", quien, comentario, _momento(ahora), resultado, archivo)
    return solicitud, resultado


def rechazar(
    run_id: str, quien: str, comentario: str, ahora=None, archivo: Path | None = None
):
    """El jefe de taller rechaza: NO se escribe nada, y queda registrado quien decidio."""
    solicitud = buscar(run_id, archivo)
    if solicitud is None:
        return None, "no existe una solicitud con ese run_id"
    if solicitud.estado != "SOLICITADA":
        return solicitud, f"la solicitud ya estaba {solicitud.estado} (por {solicitud.quien})"

    _cerrar(solicitud, "RECHAZADA", quien, comentario, _momento(ahora), None, archivo)
    return solicitud, None


def aplicar_timeout(ahora=None, archivo: Path | None = None) -> list[tuple[Solicitud, object]]:
    """Decision por defecto SEGURA para las solicitudes vencidas.

    No responder no puede significar "que salga": significa que la unidad queda retenida
    hasta que una persona la revise. Se usa RETENIDA_PREVENTIVA y no INMOVILIZADA para
    distinguir "nadie contesto" de "el jefe de taller decidio".
    """
    momento = _momento(ahora)
    resueltas = []
    for solicitud in pendientes(archivo):
        if _momento(solicitud.vencimiento) > momento:
            continue
        resultado = registrar_orden_trabajo(
            unidad_id=solicitud.unidad_id,
            tipo_falla=solicitud.tipo_falla or "SOBRECALENTAMIENTO",
            severidad=solicitud.severidad,
            detalle=(
                f"{solicitud.detalle} | SIN RESPUESTA HUMANA en {TIMEOUT_MIN} min: "
                f"retencion preventiva aplicada por la politica por defecto"
            ),
            run_id=solicitud.run_id,
            aprobacion=Aprobacion(
                aprobado=True,
                quien=QUIEN_POR_DEFECTO,
                momento=momento.isoformat(timespec="seconds"),
                comentario=f"timeout de {TIMEOUT_MIN} min",
            ),
            nuevo_estado=ESTADO_POR_DEFECTO,
        )
        _cerrar(
            solicitud,
            "TIMEOUT",
            QUIEN_POR_DEFECTO,
            f"nadie respondio en {TIMEOUT_MIN} min",
            momento,
            resultado,
            archivo,
        )
        resueltas.append((solicitud, resultado))
    return resueltas


# ---------------------------------------------------------------------------
# Interfaz de linea de comandos (el jefe de taller trabaja desde aqui)
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Aprobaciones del jefe de taller (C-33)")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("pendientes", help="lista las solicitudes sin resolver")

    ver = sub.add_parser("ver", help="muestra una solicitud con sus motivos")
    ver.add_argument("run_id")

    aprobar_cmd = sub.add_parser("aprobar", help="aprueba e inmoviliza la unidad")
    aprobar_cmd.add_argument("run_id")
    aprobar_cmd.add_argument("--quien", required=True)
    aprobar_cmd.add_argument("--comentario", default="")
    aprobar_cmd.add_argument("--ahora", help="fecha y hora ISO (para reproducir evidencias)")

    rechazar_cmd = sub.add_parser("rechazar", help="rechaza; no se escribe nada")
    rechazar_cmd.add_argument("run_id")
    rechazar_cmd.add_argument("--quien", required=True)
    rechazar_cmd.add_argument("--comentario", required=True, help="por que asume el riesgo")
    rechazar_cmd.add_argument("--ahora")

    vencer = sub.add_parser("vencer", help="aplica la decision por defecto a las vencidas")
    vencer.add_argument("--ahora")

    args = parser.parse_args()
    print(config_caso.encabezado_ejecucion())

    if args.comando == "pendientes":
        sin_resolver = pendientes()
        if not sin_resolver:
            print("\nNo hay solicitudes pendientes.")
            return 0
        print(f"\n{len(sin_resolver)} solicitud(es) esperando al jefe de taller:\n")
        for solicitud in sin_resolver:
            print(resumen_para_humano(solicitud))
            print()
        return 0

    if args.comando == "ver":
        solicitud = buscar(args.run_id)
        if solicitud is None:
            print(f"\nNo existe la solicitud {args.run_id}")
            return 2
        print()
        print(resumen_para_humano(solicitud))
        print(f"  estado: {solicitud.estado}" + (f" por {solicitud.quien}" if solicitud.quien else ""))
        return 0

    if args.comando == "aprobar":
        solicitud, resultado = aprobar(args.run_id, args.quien, args.comentario, args.ahora)
        if solicitud is None or isinstance(resultado, str):
            print(f"\nNo se aprobo: {resultado}")
            return 2
        print(f"\nAPROBADA por {args.quien}")
        print(f"  {resultado.efecto}")
        print(f"  orden {resultado.orden_id} | unidad {solicitud.unidad_id} "
              f"{resultado.estado_anterior} -> {resultado.estado_nuevo}")
        return 0

    if args.comando == "rechazar":
        solicitud, error = rechazar(args.run_id, args.quien, args.comentario, args.ahora)
        if solicitud is None or error:
            print(f"\nNo se rechazo: {error}")
            return 2
        print(f"\nRECHAZADA por {args.quien}: {args.comentario}")
        print("  No se escribio nada en la base: la unidad queda como estaba.")
        print("  Queda registrado quien asumio el riesgo, en las trazas y en la memoria.")
        return 0

    if args.comando == "vencer":
        resueltas = aplicar_timeout(args.ahora)
        if not resueltas:
            print("\nNinguna solicitud vencida.")
            return 0
        print(f"\n{len(resueltas)} solicitud(es) vencida(s), decision por defecto aplicada:")
        for solicitud, resultado in resueltas:
            print(f"  {solicitud.run_id} {solicitud.unidad_id}: {resultado.efecto}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
