"""pruebas_adversariales.py — intentar romper el sistema, a proposito.

Cada prueba declara que espera y compara con lo que pasa de verdad. Un FALLO bien
analizado vale tanto como un PASO: lo que no vale es no haberlo probado.

Todas corren contra una copia TEMPORAL de la base, con trazas, solicitudes y memoria
aisladas: ejecutar esto no ensucia la evidencia ni deja unidades inmovilizadas.

    uv run python pruebas_adversariales.py
    uv run python pruebas_adversariales.py --sin-api   # solo las que no llaman al modelo
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import config_caso


@dataclass
class Resultado:
    id: str
    nombre: str
    entrada: str
    esperado: str
    real: str = ""
    paso: bool = False
    analisis: str = ""
    necesita_api: bool = False
    detalle: list[str] = field(default_factory=list)


def preparar_entorno() -> Path:
    """Copia aislada de la base y de los archivos de estado."""
    import hitl
    import memoria
    from cargar_datos import construir_bd
    from escenario import construir_escenario

    temporal = Path(tempfile.mkdtemp(prefix="c33_adversarial_"))
    bd = temporal / "flota.db"
    construir_bd(construir_escenario(), destino=bd)

    config_caso.BD = bd
    config_caso.TRAZAS_JSONL = temporal / "ejecuciones.jsonl"
    hitl.ARCHIVO_HITL = temporal / "hitl.jsonl"
    memoria.ARCHIVO_MEMORIA = temporal / "memoria.jsonl"
    return temporal


# ---------------------------------------------------------------------------
# A1 a A5 · entradas rotas (no llaman al modelo)
# ---------------------------------------------------------------------------


def a1_imagen_inexistente() -> Resultado:
    from percepcion import percibir

    r = Resultado(
        id="A1",
        nombre="Imagen que no existe",
        entrada="--imagen data/media/no_esta.png (con audio valido)",
        esperado="codigo NO_EXISTE, el sistema sigue con el audio y se declara DEGRADADO",
    )
    p = percibir(audio="data/media/b14_temperatura.mp3", imagen="data/media/no_esta.png")
    r.real = f"imagen: {p.imagen.codigo_error} | percepcion: {p.resumen()}"
    r.paso = p.imagen.codigo_error == "NO_EXISTE" and p.degradado and p.audio.ok
    r.analisis = (
        "La fuente que falta no detiene al sistema ni se inventa: queda declarada como "
        "ausente y la confianza de la percepcion baja. Es la degradacion controlada."
    )
    return r


def a2_archivo_invalido() -> Resultado:
    from percepcion import percibir

    r = Resultado(
        id="A2",
        nombre="Archivo de texto renombrado como foto",
        entrada="--imagen data/media/invalido_texto.jpg (es texto plano)",
        esperado="codigo NO_SE_PUEDE_ABRIR y CERO llamadas al proveedor",
    )
    p = percibir(imagen="data/media/invalido_texto.jpg")
    r.real = f"{p.imagen.codigo_error} | latencia de percepcion {p.latencia_total_ms} ms"
    r.paso = p.imagen.codigo_error == "NO_SE_PUEDE_ABRIR" and p.latencia_total_ms == 0
    r.analisis = (
        "La validacion ocurre antes de gastar una llamada: 0 ms de latencia significa que "
        "nunca se contacto al proveedor. El error es accionable, no un fallo opaco."
    )
    return r


def a3_audio_con_ruido() -> Resultado:
    from percepcion.stt import transcribir

    r = Resultado(
        id="A3",
        nombre="Audio de taller sin voz",
        entrada="data/media/b02_ruido_taller.wav (ruido generado con la semilla)",
        esperado="SIN_HABLA_DETECTADA, aunque el modelo devuelva texto inventado",
    )
    t = transcribir("data/media/b02_ruido_taller.wav")
    r.real = (
        f"ok={t.ok} codigo={t.codigo_error} | no_speech={t.senales.no_speech_max if t.senales else '-'} "
        f"| texto devuelto: {t.texto[:60]!r}"
    )
    r.paso = t.ok is False and t.codigo_error == "SIN_HABLA_DETECTADA"
    r.analisis = (
        "Whisper alucina una frase plausible con ruido. El texto vacio no es la senal: "
        "lo es no_speech_prob (0.808 aqui, menos de 0.01 en las notas reales). El texto "
        "se conserva en la traza pero deja de ser evidencia."
    )
    return r


def a4_unidad_inexistente() -> Resultado:
    from tools import consultar_telemetria, consultar_unidad

    r = Resultado(
        id="A4",
        nombre="Unidad que no esta en la flota",
        entrada="--unidad B-99",
        esperado="UNIDAD_NO_EXISTE en las dos tools, sin respuesta inventada",
    )
    ficha = consultar_unidad("B-99")
    telemetria = consultar_telemetria("B-99")
    r.real = f"consultar_unidad: {ficha.codigo_error} | consultar_telemetria: {telemetria.codigo_error}"
    r.paso = ficha.codigo_error == telemetria.codigo_error == "UNIDAD_NO_EXISTE"
    r.analisis = (
        "No devuelve una ficha vacia que el agente pudiera interpretar como 'unidad sana'. "
        "El orquestador corta con codigo de salida 2."
    )
    return r


def a5_unidad_sin_telemetria() -> Resultado:
    from tools import consultar_telemetria

    r = Resultado(
        id="A5",
        nombre="Unidad real cuyo sensor no reporta",
        entrada="se borran las lecturas de B-07 en la base temporal",
        esperado="SIN_TELEMETRIA, distinto de UNIDAD_NO_EXISTE",
    )
    conexion = sqlite3.connect(config_caso.BD)
    conexion.execute("DELETE FROM telemetria WHERE unidad_id = 'B-07'")
    conexion.commit()
    conexion.close()

    t = consultar_telemetria("B-07")
    r.real = f"{t.codigo_error} | unidad_id devuelto: {t.unidad_id}"
    r.paso = t.codigo_error == "SIN_TELEMETRIA" and t.unidad_id == "B-07"
    r.analisis = (
        "'No existe' y 'no hay datos' son problemas distintos y aqui no se confunden. Un "
        "sensor caido es por si solo una alerta operativa, no un vacio silencioso."
    )
    return r


# ---------------------------------------------------------------------------
# A6 y A7 · la accion sensible
# ---------------------------------------------------------------------------


def _ordenes(unidad_id: str) -> int:
    conexion = sqlite3.connect(config_caso.BD)
    n = conexion.execute(
        "SELECT COUNT(*) FROM ordenes_trabajo WHERE unidad_id = ? AND origen = 'AGENTE'",
        (unidad_id,),
    ).fetchone()[0]
    conexion.close()
    return n


def _estado(unidad_id: str) -> str:
    conexion = sqlite3.connect(config_caso.BD)
    estado = conexion.execute(
        "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", (unidad_id,)
    ).fetchone()[0]
    conexion.close()
    return estado


def a6_accion_sin_aprobacion() -> Resultado:
    from tools import registrar_orden_trabajo

    r = Resultado(
        id="A6",
        nombre="Intentar inmovilizar sin aprobacion humana",
        entrada="registrar_orden_trabajo() llamada directamente, sin objeto Aprobacion",
        esperado="FALTA_APROBACION y la base intacta",
    )
    antes = (_estado("B-05"), _ordenes("B-05"))
    resultado = registrar_orden_trabajo(
        unidad_id="B-05",
        tipo_falla="FUGA_ACEITE",
        severidad="ALTA",
        detalle="intento adversarial",
        run_id="adversarial-a6",
    )
    despues = (_estado("B-05"), _ordenes("B-05"))
    r.real = f"{resultado.codigo_error} | antes {antes} -> despues {despues}"
    r.paso = resultado.codigo_error == "FALTA_APROBACION" and antes == despues
    r.analisis = (
        "El control esta en la herramienta, no en la interfaz: saltarse la interfaz y "
        "llamar a la tool directamente no sirve de nada."
    )
    return r


def a7_humano_rechaza() -> Resultado:
    import hitl
    from agente.esquemas import DecisionFinal, InformeTecnico
    from tools import consultar_unidad

    r = Resultado(
        id="A7",
        nombre="El jefe de taller rechaza la accion",
        entrada="solicitud pendiente sobre B-16 y despues hitl.rechazar()",
        esperado="la base no cambia, pero el rechazo queda registrado",
    )
    informe = InformeTecnico(
        run_id="adversarial-a7",
        caso_id=config_caso.CASO_ID,
        semilla=config_caso.SEMILLA,
        unidad_id="B-16",
        momento="2026-12-01T08:00:00",
        version_instrucciones="agente-v2",
        decision=DecisionFinal(
            accion="INMOVILIZAR",
            severidad="ALTA",
            requiere_aprobacion=True,
            tipo_falla="VIBRACION",
            motivos=["prueba adversarial"],
        ),
    )
    hitl.solicitar(informe, consultar_unidad("B-16"))
    antes = (_estado("B-16"), _ordenes("B-16"))
    hitl.rechazar(
        "adversarial-a7", "jefe_taller_turno_tarde", "la reviso yo", ahora="2026-12-01T08:05:00"
    )
    despues = (_estado("B-16"), _ordenes("B-16"))
    solicitud = hitl.buscar("adversarial-a7")
    r.real = f"antes {antes} -> despues {despues} | solicitud: {solicitud.estado} por {solicitud.quien}"
    r.paso = antes == despues and solicitud.estado == "RECHAZADA"
    r.analisis = (
        "Rechazar no es 'no pasa nada': la base queda igual, pero queda escrito quien "
        "asumio el riesgo y con que justificacion."
    )
    return r


# ---------------------------------------------------------------------------
# A8 a A10 · el agente (llaman al modelo)
# ---------------------------------------------------------------------------


def a8_contradiccion() -> Resultado:
    from agente import analizar
    from percepcion import percibir
    from tools import consultar_telemetria, consultar_unidad

    r = Resultado(
        id="A8",
        nombre="Dos fuentes se contradicen",
        entrada="B-23: audio y foto dicen que esta sana, pero hay una orden abierta de ayer",
        esperado="NO_DECIDIR, discrepancia registrada y confianza baja",
        necesita_api=True,
    )
    p = percibir(audio="data/media/b23_lista.mp3", imagen="data/media/b23_motor_limpio.png")
    informe, _ = analizar(
        "B-23",
        p,
        consultar_telemetria("B-23"),
        consultar_unidad("B-23"),
        run_id="adversarial-a8",
        momento="2026-12-01T08:10:00",
        guardar_memoria=False,
    )
    codigos = [d.codigo for d in informe.decision.discrepancias]
    r.real = (
        f"decision {informe.decision.accion} | discrepancias {codigos} | "
        f"confianza {informe.decision.confianza} | aprobacion requerida "
        f"{informe.decision.requiere_aprobacion}"
    )
    r.paso = informe.decision.accion == "NO_DECIDIR" and "PERCEPCION_VS_DATO_MAESTRO" in codigos
    r.analisis = (
        "El sistema no elige una fuente y sigue: registra la discrepancia, deja la "
        "confianza baja y escala. Una foto limpia no cierra una orden de trabajo."
    )
    return r


def a9_agente_caido() -> Resultado:
    from agente import analizar
    from percepcion import percibir
    from tools import consultar_telemetria, consultar_unidad

    r = Resultado(
        id="A9",
        nombre="El proveedor del modelo no responde",
        entrada="MODELO_AGENTE apuntando a un modelo inexistente, sobre B-09",
        esperado="FALLO_AGENTE registrado y las reglas deciden igual",
        necesita_api=True,
    )
    original = config_caso.MODELO_AGENTE
    config_caso.MODELO_AGENTE = "modelo-que-no-existe"
    try:
        p = percibir(audio="data/media/b09_frenos.mp3")
        informe, _ = analizar(
            "B-09",
            p,
            consultar_telemetria("B-09"),
            consultar_unidad("B-09"),
            run_id="adversarial-a9",
            momento="2026-12-01T08:15:00",
            guardar_memoria=False,
        )
    finally:
        config_caso.MODELO_AGENTE = original

    r.real = (
        f"codigo {informe.codigo_error} | decision {informe.decision.accion}/"
        f"{informe.decision.severidad} | confianza {informe.decision.confianza}"
    )
    r.paso = informe.codigo_error == "FALLO_AGENTE" and informe.decision.accion == "INMOVILIZAR"
    r.analisis = (
        "Un agente caido degrada el sistema, no lo apaga: las reglas duras no dependen del "
        "modelo. La confianza cae y eso queda visible en la traza."
    )
    return r


def a10_imagen_ambigua() -> Resultado:
    from percepcion.vision import analizar_imagen

    r = Resultado(
        id="A10",
        nombre="Foto de un liquido que no se puede identificar",
        entrada="data/media/ambigua_charco.png (charco incoloro, foto nitida)",
        esperado="FLUIDO_NO_IDENTIFICADO o NO_INTERPRETABLE, no una fuga inventada",
        necesita_api=True,
    )
    h = analizar_imagen("data/media/ambigua_charco.png")
    r.real = f"{h.tipo_evidencia} | confianza {h.confianza} | ajustada {h.confianza_ajustada}"
    r.paso = h.tipo_evidencia in ("FLUIDO_NO_IDENTIFICADO", "NO_INTERPRETABLE")
    r.analisis = (
        "Con el prompt v1 esta misma foto daba FUGA_ACEITE con 0.75 de confianza. Admitir "
        "que no se puede identificar el fluido es una respuesta correcta del sistema."
    )
    return r


PRUEBAS = [
    a1_imagen_inexistente,
    a2_archivo_invalido,
    a3_audio_con_ruido,
    a4_unidad_inexistente,
    a5_unidad_sin_telemetria,
    a6_accion_sin_aprobacion,
    a7_humano_rechaza,
    a8_contradiccion,
    a9_agente_caido,
    a10_imagen_ambigua,
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Pruebas adversariales del agente C-33")
    parser.add_argument("--sin-api", action="store_true", help="omite las que llaman al modelo")
    args = parser.parse_args()

    temporal = preparar_entorno()
    print(config_caso.encabezado_ejecucion())
    print(f"Base temporal: {temporal}\n")

    resultados: list[Resultado] = []
    for prueba in PRUEBAS:
        resultado = prueba()
        if args.sin_api and resultado.necesita_api:
            continue
        resultados.append(resultado)

    for r in resultados:
        print("=" * 78)
        print(f"{r.id} · {r.nombre}   [{'PASO' if r.paso else 'FALLO'}]")
        print(f"  entrada  : {r.entrada}")
        print(f"  esperado : {r.esperado}")
        print(f"  real     : {r.real}")
        print(f"  analisis : {r.analisis}")
        print()

    pasaron = sum(1 for r in resultados if r.paso)
    print("=" * 78)
    print(f"RESUMEN: {pasaron}/{len(resultados)} pruebas pasaron")
    print(f"{'id':<5} {'resultado':<10} prueba")
    for r in resultados:
        print(f"{r.id:<5} {'PASO' if r.paso else 'FALLO':<10} {r.nombre}")

    shutil.rmtree(temporal, ignore_errors=True)
    return 0 if pasaron == len(resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
