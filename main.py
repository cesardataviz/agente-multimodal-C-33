"""main.py — orquestador del agente multimodal C-33.

Estado: Hito 2. Ya procesa las CUATRO fuentes por separado y mide cada etapa:

    percepcion  audio   -> STT        (puede estar equivocada)
    percepcion  imagen  -> vision     (puede estar equivocada)
    instrumental telemetria           (puede estar descalibrada)
    dato maestro ficha en SQLite      (tiene autoridad)

Lo que todavia NO hace: combinarlas en una inferencia y proponer una accion. Esa es la
diferencia entre mostrar fuentes y razonar sobre ellas, y llega en el Hito 4 con el
agente; la aprobacion humana, en el Hito 5.

    uv run python main.py --unidad B-14
    uv run python main.py --unidad B-14 --audio data/media/b14_temperatura.mp3 \\
        --imagen data/media/b14_fuga_refrigerante.png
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
from percepcion import percibir


def analizar_parametros() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agente multimodal de triaje de flota (C-33)")
    parser.add_argument("--caso-id", default=CASO_ID)
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--unidad", required=True, help="por ejemplo B-14")
    parser.add_argument("--audio", help="nota de voz del mecanico")
    parser.add_argument("--imagen", help="foto del componente")
    parser.add_argument(
        "--sin-cache",
        action="store_true",
        help="fuerza llamar al proveedor aunque haya resultado guardado",
    )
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

    print("\nPERCEPCION (evidencia, puede estar equivocada)")
    percepcion = percibir(
        audio=args.audio, imagen=args.imagen, usar_cache=not args.sin_cache
    )

    if percepcion.audio is None:
        print("  audio : no entregado")
    elif percepcion.audio.ok:
        audio = percepcion.audio
        print(f"  audio : \"{audio.texto}\"")
        print(
            f"          confianza {audio.confianza} "
            f"(prob_media {audio.senales.prob_media}, no_speech {audio.senales.no_speech_max}) "
            f"| {audio.duracion_s} s | {audio.latencia_ms} ms"
            f"{f' | desde cache (la llamada original costo {audio.latencia_original_ms} ms)' if audio.desde_cache else ''}"
        )
    else:
        print(f"  audio : NO USABLE [{percepcion.audio.codigo_error}] {percepcion.audio.error}")

    if percepcion.imagen is None:
        print("  imagen: no entregada")
    elif percepcion.imagen.ok:
        imagen = percepcion.imagen
        print(f"  imagen: {imagen.tipo_evidencia} en {imagen.componente}")
        print(f"          {imagen.descripcion}")
        for hecho in imagen.evidencia_observada:
            print(f"          - {hecho}")
        if imagen.alternativas_descartadas:
            print(f"          descarto: {imagen.alternativas_descartadas}")
        print(
            f"          confianza del modelo {imagen.confianza} | calidad "
            f"{imagen.calidad_imagen} (factor {imagen.factor_calidad}) "
            f"-> confianza ajustada {imagen.confianza_ajustada} "
            f"| {imagen.latencia_ms} ms"
            f"{f' | desde cache (la llamada original costo {imagen.latencia_original_ms} ms)' if imagen.desde_cache else ''}"
        )
    else:
        print(f"  imagen: NO USABLE [{percepcion.imagen.codigo_error}] {percepcion.imagen.error}")

    print(f"\n  estado de la percepcion: {percepcion.resumen()}")
    if percepcion.degradado:
        print(
            "  DEGRADADO: el sistema sigue con las fuentes disponibles y lo declara;\n"
            "             la confianza baja y la decision quedara mas expuesta al humano."
        )

    print("\nLATENCIAS")
    if percepcion.audio:
        print(f"  etapa STT    {percepcion.audio.latencia_ms:>6} ms")
    if percepcion.imagen:
        print(f"  etapa VISION {percepcion.imagen.latencia_ms:>6} ms")
    print(f"  percepcion   {percepcion.latencia_total_ms:>6} ms")

    print(
        "\nHasta aqui el sistema solo PERCIBE y CONSULTA. Combinar las cuatro fuentes en\n"
        "una inferencia con confianza, y proponer una accion, es el Hito 4."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
