"""main.py — orquestador del agente multimodal C-33.

Estado: Hito 3. Las cuatro fuentes llegan ya por su camino definitivo:

    PERCEPCION   audio  -> STT                       (evidencia, puede estar equivocada)
    PERCEPCION   imagen -> vision                    (evidencia, puede estar equivocada)
    EVIDENCIA    telemetria -> tool consultar_telemetria   (puede estar descalibrada)
    DATO MAESTRO ficha      -> tool consultar_unidad       (tiene autoridad)

El dato maestro NO se lee del escenario en memoria: se consulta por tool contra SQLite,
que es como lo hara el agente. Si el orquestador leyera por un camino y el agente por
otro, el diagrama y el codigo dejarian de describir el mismo sistema.

Lo que todavia NO hace: combinar las cuatro fuentes en una inferencia y proponer una
accion (Hito 4), ni pedir la aprobacion del jefe de taller (Hito 5). La tool de accion ya
existe y ya esta protegida: sin aprobacion no escribe nada.

    uv run python main.py --unidad B-14
    uv run python main.py --unidad B-14 --audio data/media/b14_temperatura.mp3 \\
        --imagen data/media/b14_fuga_refrigerante.png
"""

from __future__ import annotations

import argparse

import config_caso
from config_caso import CASO_ID, SEMILLA, encabezado_ejecucion
from percepcion import percibir
from tools import consultar_telemetria, consultar_unidad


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


def mostrar_dato_maestro(ficha) -> None:
    print("\nDATO MAESTRO (tool consultar_unidad | tiene autoridad, puede estar desactualizado)")
    print(f"  unidad {ficha.unidad_id} | {ficha.marca} {ficha.modelo} ({ficha.anio})")
    print(f"  estado operativo: {ficha.estado_operativo}")
    print(
        f"  km total {ficha.km_total} | desde el ultimo servicio {ficha.km_desde_servicio} "
        f"de {ficha.intervalo_servicio_km} -> "
        f"{'VENCIDO' if ficha.servicio_vencido else 'al dia'}"
    )
    print(f"  ordenes de trabajo abiertas: {len(ficha.ordenes_abiertas)}")
    for orden in ficha.ordenes_abiertas:
        marca = " [INMOVILIZA SIEMPRE]" if orden.inmoviliza_siempre else ""
        print(
            f"    {orden.orden_id} {orden.tipo_falla} ({orden.sistema}, "
            f"{orden.severidad_base}){marca} abierta hace {orden.dias_abierta} dias "
            f"[{orden.origen}]"
        )
    if ficha.asignacion:
        a = ficha.asignacion
        print(
            f"  asignacion de hoy: {a.ruta_id} {a.origen}-{a.destino} ({a.km} km, "
            f"perfil {a.perfil}) salida {a.hora_salida}"
        )
        print(
            f"  pasajeros {a.pasajeros_programados}/{a.asientos} (ocupacion {a.ocupacion}) "
            f"-> criticidad {a.criticidad}"
        )
    print(f"  [{ficha.latencia_ms} ms]")


def mostrar_telemetria(estado) -> None:
    print("\nEVIDENCIA INSTRUMENTAL (tool consultar_telemetria | puede estar descalibrada)")
    if not estado.ok:
        print(f"  NO DISPONIBLE [{estado.codigo_error}] {estado.error}")
        return
    u, um = estado.ultima, estado.umbrales
    print(f"  lectura de {u.momento} (tendencia de temperatura: {estado.tendencia_temp})")
    print(f"    temperatura refrigerante {u.temp_refrigerante_c} C (critica {um.temp_critica_c})")
    print(f"    presion de aceite        {u.presion_aceite_bar} bar (minima {um.presion_min_bar})")
    print(f"    vibracion                {u.vibracion_mm_s} mm/s (maxima {um.vibracion_max_mm_s})")
    print(f"  alertas: {'; '.join(estado.alertas) if estado.alertas else 'ninguna'}")
    print(f"  [{estado.latencia_ms} ms | {len(estado.previas)} lecturas previas]")


def mostrar_percepcion(percepcion) -> None:
    print("\nPERCEPCION (evidencia, puede estar equivocada)")

    if percepcion.audio is None:
        print("  audio : no entregado")
    elif percepcion.audio.ok:
        audio = percepcion.audio
        print(f'  audio : "{audio.texto}"')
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


def main() -> int:
    args = analizar_parametros()
    print(encabezado_ejecucion())

    if not config_caso.BD.exists():
        print(f"ERROR: no existe {config_caso.BD}")
        print("       Ejecuta primero: uv run python cargar_datos.py")
        return 3
    if args.semilla != SEMILLA:
        print(
            f"AVISO: la base fue construida con la semilla {SEMILLA}. Para usar la "
            f"{args.semilla} hay que reconstruirla con cargar_datos.py."
        )

    unidad_id = args.unidad.upper()
    ficha = consultar_unidad(unidad_id)
    if not ficha.ok:
        # Dato inexistente: error explicito, no lista vacia (leccion del modulo 3).
        print(f"\nERROR [{ficha.codigo_error}] {ficha.error}")
        return 2

    telemetria = consultar_telemetria(unidad_id)
    mostrar_dato_maestro(ficha)
    mostrar_telemetria(telemetria)

    percepcion = percibir(audio=args.audio, imagen=args.imagen, usar_cache=not args.sin_cache)
    mostrar_percepcion(percepcion)

    print("\nLATENCIAS POR ETAPA")
    if percepcion.audio:
        print(f"  STT                   {percepcion.audio.latencia_ms:>6} ms")
    if percepcion.imagen:
        print(f"  VISION                {percepcion.imagen.latencia_ms:>6} ms")
    print(f"  tool unidad           {ficha.latencia_ms:>6} ms")
    print(f"  tool telemetria       {telemetria.latencia_ms:>6} ms")
    total = percepcion.latencia_total_ms + ficha.latencia_ms + telemetria.latencia_ms
    print(f"  total (sin agente)    {total:>6} ms")

    print(
        "\nEl sistema percibe y consulta. Combinar las cuatro fuentes en una inferencia con\n"
        "confianza y proponer una accion es el Hito 4; pedir la aprobacion del jefe de\n"
        "taller antes de ejecutarla, el Hito 5. La tool de accion ya exige esa aprobacion."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
