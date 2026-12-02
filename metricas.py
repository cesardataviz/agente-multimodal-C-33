"""Metricas agregadas sobre `trazas/ejecuciones.jsonl`.

No son numeros para decorar un informe: cada uno responde una pregunta que me haria en
operacion.

    p95 de latencia por etapa    -> que etapa hace esperar al mecanico en el patio
    tasa de error por etapa      -> que proveedor o que entrada esta fallando
    aciertos de cache            -> cuanto estoy pagando de mas
    reparto de decisiones        -> si el sistema inmoviliza de mas (fatiga de alertas)
    tasa de aprobacion           -> si el jefe de taller le cree al agente
    espera del HITL              -> cuanto tarda en responder una persona de verdad
    costo por ejecucion          -> cuanto cuesta operar esto al dia

Se calcula con la libreria estandar: son unas pocas decenas de eventos, no hace falta
nada mas. Si el volumen creciera, estas mismas lineas JSON se cargan en cualquier parte.

    uv run python metricas.py
    uv run python metricas.py --json        (para pegarlo en el informe)
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

import config_caso
from observabilidad import leer


def percentil(valores: list[float], fraccion: float) -> float:
    """Percentil por el metodo del indice mas cercano. Con pocas muestras es lo honesto."""
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    indice = max(0, min(len(ordenados) - 1, round(fraccion * (len(ordenados) - 1))))
    return round(ordenados[indice], 1)


def calcular(archivo: Path | None = None) -> dict:
    eventos = leer(archivo)
    ejecuciones = [e for e in eventos if e.get("tipo", "ejecucion") == "ejecucion"]
    hitl = [e for e in eventos if e.get("tipo") == "hitl"]

    latencias_etapa: dict[str, list[float]] = defaultdict(list)
    errores_etapa: Counter = Counter()
    intentos_etapa: Counter = Counter()
    cache_hits: Counter = Counter()
    tools_usadas: Counter = Counter()
    errores_tool: Counter = Counter()

    for ejecucion in ejecuciones:
        for etapa in ejecucion.get("etapas", []):
            nombre = etapa["nombre"]
            intentos_etapa[nombre] += 1
            # Un acierto de cache no mide al proveedor: se cuenta aparte para que no
            # hunda artificialmente el p95 (ver DECISIONES · D11).
            if etapa.get("desde_cache"):
                cache_hits[nombre] += 1
            else:
                latencias_etapa[nombre].append(etapa["latencia_ms"])
            if not etapa.get("ok", True):
                errores_etapa[nombre] += 1
        for llamada in ejecucion.get("tools", []):
            tools_usadas[llamada["tool"]] += 1
            if not llamada.get("ok", True):
                errores_tool[f"{llamada['tool']}:{llamada.get('codigo_error')}"] += 1

    totales = [e["latencia_total_ms"] for e in ejecuciones]
    con_error = [e for e in ejecuciones if e.get("errores")]
    decisiones = Counter(e.get("accion_final") for e in ejecuciones if e.get("accion_final"))
    propuestas = Counter(e.get("accion_propuesta") for e in ejecuciones if e.get("accion_propuesta"))
    discrepancias = Counter(
        codigo for e in ejecuciones for codigo in e.get("discrepancias", [])
    )

    # El archivo es append-only: una solicitud deja un evento SOLICITADA y despues otro
    # con su resolucion. El estado que vale es el ULTIMO de cada run_id; contar los
    # eventos daria tres pendientes donde hay tres resueltas.
    ultimo_hitl: dict[str, dict] = {}
    for evento in hitl:
        ultimo_hitl[evento["run_id"]] = evento
    estados_hitl = Counter(e["estado"] for e in ultimo_hitl.values())
    esperas = [
        e["espera_min"] for e in ultimo_hitl.values() if e.get("espera_min") is not None
    ]
    decididas = estados_hitl["APROBADA"] + estados_hitl["RECHAZADA"]

    return {
        "caso_id": config_caso.CASO_ID,
        "semilla": config_caso.SEMILLA,
        "ejecuciones": len(ejecuciones),
        "latencia_total_ms": {
            "p50": percentil(totales, 0.50),
            "p95": percentil(totales, 0.95),
            "max": max(totales) if totales else 0,
        },
        "latencia_por_etapa_ms": {
            nombre: {
                "n": len(valores),
                "p50": percentil(valores, 0.50),
                "p95": percentil(valores, 0.95),
                "media": round(mean(valores), 1) if valores else 0,
            }
            for nombre, valores in sorted(latencias_etapa.items())
        },
        "aciertos_de_cache": {
            nombre: f"{cache_hits[nombre]}/{intentos_etapa[nombre]}"
            for nombre in sorted(intentos_etapa)
            if cache_hits[nombre]
        },
        "tasa_de_error": {
            "ejecuciones_con_error": len(con_error),
            "porcentaje": round(100 * len(con_error) / len(ejecuciones), 1) if ejecuciones else 0.0,
            "por_etapa": dict(errores_etapa),
            "por_tool": dict(errores_tool),
        },
        "tools_usadas": dict(tools_usadas),
        "decisiones": dict(decisiones),
        "propuestas_del_agente": dict(propuestas),
        "veces_que_la_politica_endurecio": sum(
            1
            for e in ejecuciones
            if e.get("accion_propuesta")
            and e.get("accion_final")
            and e["accion_propuesta"] != e["accion_final"]
        ),
        "discrepancias_detectadas": dict(discrepancias),
        "hitl": {
            "solicitudes": len(ultimo_hitl),
            "pendientes": estados_hitl["SOLICITADA"],
            "resueltas": {
                estado: n for estado, n in estados_hitl.items() if estado != "SOLICITADA"
            },
            "tasa_de_aprobacion": (
                round(100 * estados_hitl["APROBADA"] / decididas, 1) if decididas else None
            ),
            "espera_min_p50": percentil(esperas, 0.50),
            "espera_min_max": max(esperas) if esperas else 0,
        },
        "costo": {
            "tokens_entrada": sum(e.get("tokens_entrada", 0) for e in ejecuciones),
            "tokens_salida": sum(e.get("tokens_salida", 0) for e in ejecuciones),
            "usd_total": round(sum(e.get("costo_usd", 0.0) for e in ejecuciones), 6),
            "usd_por_ejecucion": (
                round(sum(e.get("costo_usd", 0.0) for e in ejecuciones) / len(ejecuciones), 6)
                if ejecuciones
                else 0.0
            ),
        },
    }


def imprimir(m: dict) -> None:
    print(config_caso.encabezado_ejecucion())
    print(f"\n{m['ejecuciones']} ejecuciones registradas en {config_caso.TRAZAS_JSONL}")

    print("\nLATENCIA TOTAL (ms)")
    t = m["latencia_total_ms"]
    print(f"  p50 {t['p50']} | p95 {t['p95']} | max {t['max']}")

    print("\nLATENCIA POR ETAPA (ms, sin contar aciertos de cache)")
    print(f"  {'etapa':<10} {'n':>3} {'p50':>9} {'p95':>9} {'media':>9}")
    for nombre, valores in m["latencia_por_etapa_ms"].items():
        print(
            f"  {nombre:<10} {valores['n']:>3} {valores['p50']:>9} {valores['p95']:>9} "
            f"{valores['media']:>9}"
        )
    if m["aciertos_de_cache"]:
        print(f"  aciertos de cache: {m['aciertos_de_cache']}")

    print("\nERRORES")
    e = m["tasa_de_error"]
    print(f"  ejecuciones con algun error: {e['ejecuciones_con_error']} ({e['porcentaje']} %)")
    print(f"  por etapa: {e['por_etapa'] or 'ninguno'}")
    print(f"  por tool : {e['por_tool'] or 'ninguno'}")

    print("\nDECISIONES")
    print(f"  del sistema : {m['decisiones']}")
    print(f"  del agente  : {m['propuestas_del_agente']}")
    print(f"  la politica endurecio la propuesta {m['veces_que_la_politica_endurecio']} vez(ces)")
    print(f"  discrepancias detectadas: {m['discrepancias_detectadas'] or 'ninguna'}")

    print("\nHUMAN IN THE LOOP")
    h = m["hitl"]
    print(
        f"  {h['solicitudes']} solicitud(es) | pendientes: {h['pendientes']} | "
        f"resueltas: {h['resueltas'] or 'ninguna'}"
    )
    print(
        f"  tasa de aprobacion: "
        f"{str(h['tasa_de_aprobacion']) + ' %' if h['tasa_de_aprobacion'] is not None else 'sin datos'}"
        f" (sobre aprobadas + rechazadas, el timeout no cuenta como decision humana)"
    )
    print(f"  espera p50 {h['espera_min_p50']} min | maxima {h['espera_min_max']} min")

    print("\nCOSTO")
    c = m["costo"]
    print(
        f"  {c['tokens_entrada']} tokens de entrada + {c['tokens_salida']} de salida | "
        f"{c['usd_total']} USD en total, {c['usd_por_ejecucion']} USD por ejecucion"
    )
    print("  (tarifas de referencia configurables; sirven para comparar, no como factura)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Metricas del agente C-33")
    parser.add_argument("--json", action="store_true", help="salida en JSON")
    args = parser.parse_args()

    metricas = calcular()
    if args.json:
        print(json.dumps(metricas, indent=2, ensure_ascii=False))
    else:
        imprimir(metricas)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
