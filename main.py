"""main.py — orquestador del agente multimodal C-33.

Estado: ESQUELETO del Hito 1. Hoy solo muestra el estado de una unidad combinando las
dos fuentes que ya existen (telemetria y dato maestro). Las fuentes de percepcion
(--audio y --imagen) se aceptan en la linea de comandos pero todavia no se procesan:
eso llega en el Hito 2, y el agente que las fusiona en el Hito 4.

    uv run python main.py --unidad B-14
    uv run python main.py --unidad B-14 --audio data/media/b14.m4a --imagen data/media/b14.jpg
"""

from __future__ import annotations

import argparse

from config_caso import CASO_ID, SEMILLA, encabezado_ejecucion
from escenario import (
    alertas_telemetria,
    construir_escenario,
    criticidad,
    estado_operativo_inicial,
)


def analizar_parametros() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agente multimodal de triaje de flota (C-33)")
    parser.add_argument("--caso-id", default=CASO_ID)
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--unidad", required=True, help="por ejemplo B-14")
    parser.add_argument("--audio", help="nota de voz del mecanico (Hito 2)")
    parser.add_argument("--imagen", help="foto del componente (Hito 2)")
    return parser.parse_args()


def main() -> int:
    args = analizar_parametros()
    escenario = construir_escenario(args.caso_id, args.semilla)

    print(encabezado_ejecucion())
    unidad_id = args.unidad.upper()
    if unidad_id not in escenario.unidades:
        # Dato inexistente: error explicito, no lista vacia (leccion del modulo 3).
        print(f"ERROR: la unidad {unidad_id} no existe en el catalogo de {len(escenario.unidades)} unidades.")
        print(f"       Unidades validas: {', '.join(escenario.unidades)}")
        return 2

    unidad = escenario.unidades[unidad_id]
    modelo = escenario.modelos[unidad.modelo_id]
    lectura = escenario.ultima_lectura(unidad_id)
    umbrales = escenario.umbrales_de(unidad_id)
    mantenimiento = escenario.mantenimiento[unidad_id]
    asignacion = escenario.asignaciones[unidad_id]
    ruta = escenario.rutas[asignacion.ruta_id]
    abiertas = escenario.ordenes_abiertas(unidad_id)
    alertas = alertas_telemetria(lectura, umbrales)

    print(f"\nUnidad {unidad_id} | {modelo.marca} {modelo.modelo} ({unidad.anio})")
    print(f"  estado operativo (dato maestro): {estado_operativo_inicial(escenario, unidad_id)}")

    print("\nEVIDENCIA INSTRUMENTAL (telemetria, puede estar descalibrada)")
    print(f"  lectura de {lectura.momento}")
    print(f"    temperatura refrigerante {lectura.temp_refrigerante_c} C (critica {umbrales.temp_critica_c})")
    print(f"    presion de aceite        {lectura.presion_aceite_bar} bar (minima {umbrales.presion_min_bar})")
    print(f"    vibracion                {lectura.vibracion_mm_s} mm/s (maxima {umbrales.vibracion_max_mm_s})")
    print(f"  alertas: {'; '.join(alertas) if alertas else 'ninguna'}")

    print("\nDATO MAESTRO (tiene autoridad, puede estar desactualizado)")
    print(
        f"  km total {mantenimiento.km_total} | desde el ultimo servicio "
        f"{mantenimiento.km_desde_servicio} de {mantenimiento.intervalo_servicio_km} "
        f"-> {'VENCIDO' if mantenimiento.servicio_vencido else 'al dia'}"
    )
    print(f"  ordenes de trabajo abiertas: {len(abiertas)}")
    for orden in abiertas:
        print(f"    {orden.orden_id} {orden.tipo_falla} (abierta {orden.fecha_apertura})")
    print(
        f"  asignacion de hoy: {ruta.ruta_id} {ruta.origen}-{ruta.destino} "
        f"({ruta.km} km, perfil {ruta.perfil}) salida {asignacion.hora_salida}"
    )
    print(
        f"  pasajeros {asignacion.pasajeros_programados}/{asignacion.asientos} "
        f"(ocupacion {asignacion.ocupacion}) -> criticidad {criticidad(asignacion, ruta)}"
    )

    print("\nPERCEPCION (pendiente, Hito 2)")
    print(f"  audio : {args.audio or 'no entregado'}")
    print(f"  imagen: {args.imagen or 'no entregada'}")
    print("\nSin percepcion ni agente todavia: este esqueleto no propone ninguna accion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
