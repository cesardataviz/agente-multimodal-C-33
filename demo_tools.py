"""demo_tools.py — recorre las tres tools y muestra su contrato y sus errores.

Sirve para el video (minuto de codigo y de demo) y para generar la evidencia del Hito 3.
La parte de ESCRITURA modifica `data/flota.db` de verdad: ese es justamente el punto, que
el efecto sea verificable. Para volver al escenario original:

    uv run python cargar_datos.py

    uv run python demo_tools.py            # solo lectura
    uv run python demo_tools.py --escribir # incluye la accion protegida
"""

from __future__ import annotations

import argparse
import sqlite3

import config_caso
from config_caso import encabezado_ejecucion
from tools import (
    Aprobacion,
    consultar_telemetria,
    consultar_unidad,
    registrar_orden_trabajo,
)

RUN_ID = "demo-hito3"


def titulo(texto: str) -> None:
    print()
    print("=" * 78)
    print(texto)
    print("=" * 78)


def estado_en_bd(unidad_id: str) -> tuple[str, list[tuple]]:
    conexion = sqlite3.connect(config_caso.BD)
    estado = conexion.execute(
        "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", (unidad_id,)
    ).fetchone()[0]
    ordenes = conexion.execute(
        "SELECT orden_id, tipo_falla, origen, run_id FROM ordenes_trabajo "
        "WHERE unidad_id = ? ORDER BY orden_id",
        (unidad_id,),
    ).fetchall()
    conexion.close()
    return estado, ordenes


def mostrar_bd(unidad_id: str, momento: str) -> None:
    estado, ordenes = estado_en_bd(unidad_id)
    print(f"  [SQL {momento}] estado_operativo de {unidad_id}: {estado}")
    print(f"  [SQL {momento}] ordenes de {unidad_id}: {ordenes or 'ninguna'}")


def demo_lectura() -> None:
    titulo("TOOL 1 · consultar_unidad('B-14') · DATO MAESTRO, solo lectura")
    ficha = consultar_unidad("B-14")
    print(ficha.model_dump_json(indent=2, exclude={"argumentos"}))

    titulo("TOOL 1 · error: la unidad no existe (no es una lista vacia)")
    print(consultar_unidad("B-99").model_dump_json(indent=2))

    titulo("TOOL 2 · consultar_telemetria('B-14') · EVIDENCIA INSTRUMENTAL")
    print(consultar_telemetria("B-14").model_dump_json(indent=2, exclude={"argumentos"}))

    titulo("TOOL 2 · unidad sana: la misma tool, sin alertas")
    estado = consultar_telemetria("B-07")
    print(f"  en_alerta = {estado.en_alerta} | alertas = {estado.alertas}")
    print(f"  ultima lectura: {estado.ultima.model_dump()}")
    print(f"  umbrales del modelo: {estado.umbrales.model_dump()}")


def demo_escritura() -> None:
    unidad = "B-14"
    detalle = "104.1 C contra una critica de 98.0 y fuga de refrigerante visible en la foto"

    titulo("TOOL 3 · ACCION PROTEGIDA · estado inicial en la base")
    mostrar_bd(unidad, "antes")

    titulo("TOOL 3 · intento SIN aprobacion -> no debe escribir nada")
    resultado = registrar_orden_trabajo(
        unidad_id=unidad,
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle=detalle,
        run_id=f"{RUN_ID}-sin-aprobacion",
    )
    print(f"  ok={resultado.ok} codigo={resultado.codigo_error}")
    print(f"  {resultado.error}")
    mostrar_bd(unidad, "despues")

    titulo("TOOL 3 · el jefe de taller RECHAZA -> no debe escribir nada")
    resultado = registrar_orden_trabajo(
        unidad_id=unidad,
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle=detalle,
        run_id=f"{RUN_ID}-rechazo",
        aprobacion=Aprobacion(
            aprobado=False,
            quien="jefe_taller_turno_manana",
            momento="2026-11-30T06:12",
            comentario="mandenla, el reemplazo llega recien a las nueve",
        ),
    )
    print(f"  ok={resultado.ok} codigo={resultado.codigo_error}")
    print(f"  {resultado.error}")
    mostrar_bd(unidad, "despues")

    titulo("TOOL 3 · el jefe de taller APRUEBA -> efecto persistente")
    resultado = registrar_orden_trabajo(
        unidad_id=unidad,
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle=detalle,
        run_id=RUN_ID,
        aprobacion=Aprobacion(
            aprobado=True, quien="jefe_taller_turno_manana", momento="2026-11-30T06:14"
        ),
    )
    print(resultado.model_dump_json(indent=2, exclude={"argumentos"}))
    mostrar_bd(unidad, "despues")

    titulo("TOOL 3 · se repite la MISMA ejecucion (run_id) -> idempotente")
    repetida = registrar_orden_trabajo(
        unidad_id=unidad,
        tipo_falla="SOBRECALENTAMIENTO",
        severidad="ALTA",
        detalle=detalle,
        run_id=RUN_ID,
        aprobacion=Aprobacion(
            aprobado=True, quien="jefe_taller_turno_manana", momento="2026-11-30T06:15"
        ),
    )
    print(f"  ok={repetida.ok} ya_existia={repetida.ya_existia} orden_id={repetida.orden_id}")
    print(f"  efecto: {repetida.efecto}")
    mostrar_bd(unidad, "despues")

    titulo("TOOL 3 · argumentos invalidos (el agente no inventa categorias)")
    for campo, valor in [
        ("tipo_falla", "MOTOR_RARO"),
        ("severidad", "URGENTISIMA"),
        ("nuevo_estado", "DESGUACE"),
    ]:
        argumentos = {
            "unidad_id": unidad,
            "tipo_falla": "SOBRECALENTAMIENTO",
            "severidad": "ALTA",
            "detalle": detalle,
            "run_id": f"{RUN_ID}-invalido",
            "aprobacion": Aprobacion(
                aprobado=True, quien="jefe_taller_turno_manana", momento="2026-11-30T06:16"
            ),
        }
        argumentos[campo] = valor
        malo = registrar_orden_trabajo(**argumentos)
        print(f"  {campo}={valor!r:<16} -> {malo.codigo_error}: {malo.error}")

    titulo("TOOL 1 · la ficha ya refleja el efecto (lo ve el resto del sistema)")
    ficha = consultar_unidad(unidad)
    print(f"  estado_operativo: {ficha.estado_operativo}")
    for orden in ficha.ordenes_abiertas:
        print(f"  {orden.orden_id} {orden.tipo_falla} [{orden.origen}]")
    print("\n  Para volver al escenario original: uv run python cargar_datos.py")


def main() -> int:
    parser = argparse.ArgumentParser(description="Demostracion de las tools del C-33")
    parser.add_argument(
        "--escribir", action="store_true", help="incluye la tool de accion (modifica la base)"
    )
    args = parser.parse_args()

    print(encabezado_ejecucion())
    demo_lectura()
    if args.escribir:
        demo_escritura()
    else:
        print("\n(para ver la tool de accion: uv run python demo_tools.py --escribir)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
