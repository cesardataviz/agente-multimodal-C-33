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
import uuid
from datetime import datetime

import config_caso
import hitl
from agente import analizar
from config_caso import CASO_ID, SEMILLA, encabezado_ejecucion
from observabilidad import construir_traza, escribir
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
    parser.add_argument("--run-id", help="identificador de la ejecucion (por defecto, uno nuevo)")
    parser.add_argument("--momento", help="fecha y hora ISO de la ejecucion (para demostrar la memoria)")
    parser.add_argument(
        "--sin-memoria",
        action="store_true",
        help="ignora el expediente previo de la unidad (control del experimento)",
    )
    parser.add_argument(
        "--sin-agente", action="store_true", help="solo percepcion y consultas, sin llamar al modelo"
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


def mostrar_informe(informe) -> None:
    print("\nINFERENCIA DEL AGENTE (probabilistica, puede equivocarse)")
    if informe.codigo_error:
        print(f"  EL AGENTE NO RESPONDIO [{informe.codigo_error}] {informe.error}")
        print("  Las reglas deterministas deciden igual: el sistema degrada, no se apaga.")
    else:
        propuesta = informe.propuesta
        print(f"  lectura del reporte: {propuesta.lectura_audio.sintoma_principal or '(sin reporte)'}")
        print(
            f"    sistema {propuesta.lectura_audio.sistema_implicado} | "
            f"sugiere falla: {propuesta.lectura_audio.sugiere_falla} | "
            f"urgencia {propuesta.lectura_audio.urgencia_percibida}"
        )
        print(f"  inferencia: {propuesta.inferencia}")
        print(
            f"  propone {propuesta.accion_propuesta} / {propuesta.severidad_propuesta} "
            f"(confianza {propuesta.confianza}) apoyado en: "
            f"{', '.join(propuesta.fuentes_que_sostienen)}"
        )

    decision = informe.decision
    print("\nDECISION DEL SISTEMA (determinista, auditable)")
    print(
        f"  >>> {decision.accion} / severidad {decision.severidad} "
        f"| confianza {decision.confianza} "
        f"| tipo de falla {decision.tipo_falla or 'sin clasificar'}"
    )
    if decision.modificada_por_politica:
        print("      (la politica modifico la propuesta del agente)")
    if decision.modificada_por_memoria:
        print("      (la memoria de la unidad cambio la decision)")
    print("  motivos:")
    for motivo in decision.motivos:
        print(f"    - {motivo}")
    if decision.discrepancias:
        print("  DISCREPANCIAS ENTRE FUENTES:")
        for discrepancia in decision.discrepancias:
            print(f"    [{discrepancia.codigo}] {discrepancia.detalle}")
            print(f"      autoridad: {discrepancia.autoridad}")
    if informe.propuesta:
        print(f"\n  mensaje para el mecanico (se leera por TTS):")
        print(f"    \"{informe.propuesta.mensaje_para_mecanico}\"")
    print(
        f"\n  run_id {informe.run_id} | instrucciones {informe.version_instrucciones} "
        f"| fuentes: {', '.join(informe.fuentes_disponibles)}"
        + (f" | ausentes: {', '.join(informe.fuentes_ausentes)}" if informe.fuentes_ausentes else "")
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

    run_id = args.run_id or f"run-{uuid.uuid4().hex[:8]}"
    momento = args.momento or datetime.now().isoformat(timespec="seconds")

    informe = None
    if not args.sin_agente:
        informe, _ = analizar(
            unidad_id,
            percepcion,
            telemetria,
            ficha,
            run_id=run_id,
            momento=momento,
            usar_memoria=not args.sin_memoria,
        )
        mostrar_informe(informe)

    # La traza se escribe SIEMPRE, haya habido agente o no, y aunque algo haya fallado.
    traza = construir_traza(run_id, unidad_id, momento, percepcion, ficha, telemetria, informe)
    escribir(traza)

    print("\nLATENCIAS POR ETAPA")
    if percepcion.audio:
        print(f"  STT                   {percepcion.audio.latencia_ms:>6} ms")
    if percepcion.imagen:
        print(f"  VISION                {percepcion.imagen.latencia_ms:>6} ms")
    print(f"  tool unidad           {ficha.latencia_ms:>6} ms")
    print(f"  tool telemetria       {telemetria.latencia_ms:>6} ms")
    total = percepcion.latencia_total_ms + ficha.latencia_ms + telemetria.latencia_ms
    if informe:
        print(f"  AGENTE                {informe.latencia_agente_ms:>6} ms")
        total += informe.latencia_agente_ms
        print(
            f"  tokens {informe.tokens_entrada} entrada / {informe.tokens_salida} salida "
            f"| costo estimado {informe.costo_usd} USD"
        )
    print(f"  total                 {total:>6} ms")

    print(f"\n  traza escrita en {config_caso.TRAZAS_JSONL} (run_id {run_id})")

    # --- AQUI SE INTERRUMPE EL FLUJO ---------------------------------------
    if informe and informe.decision.requiere_aprobacion:
        solicitud = hitl.solicitar(informe, ficha)
        print("\n" + "=" * 78)
        print("PAUSA · ESTA ACCION NECESITA LA APROBACION DEL JEFE DE TALLER")
        print("=" * 78)
        print(
            f"Inmovilizar la {unidad_id} deja sin cubrir {solicitud.ruta} con "
            f"{solicitud.pasajeros} pasajeros programados. El sistema NO escribio nada."
        )
        print(f"\nLa decision se toma desde otro proceso, con este run_id:\n")
        print(f"  uv run python hitl.py ver {run_id}")
        print(f"  uv run python hitl.py aprobar {run_id} --quien jefe_taller_turno_manana")
        print(f"  uv run python hitl.py rechazar {run_id} --quien jefe_taller_turno_manana \\")
        print(f"      --comentario \"por que asume el riesgo\"")
        print(
            f"\nSi nadie responde antes de {solicitud.vencimiento} "
            f"(+{hitl.TIMEOUT_MIN} min), `hitl.py vencer` aplica la decision por defecto\n"
            f"segura: la unidad pasa a {hitl.ESTADO_POR_DEFECTO} y NO sale a ruta."
        )
    elif informe and informe.decision.accion == "NO_DECIDIR":
        print(
            "\nESCALADO SIN ACCION: no hay nada que aprobar porque el sistema no propone\n"
            "ninguna accion. La discrepancia queda registrada en la traza para que una\n"
            "persona la revise."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
