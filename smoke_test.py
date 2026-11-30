"""smoke_test.py — prueba minima sin dependencias externas ni API.

Sirve para dos cosas:

1. Verificar en otra maquina que el proyecto quedo bien instalado (requisito del enunciado).
2. **Blindar la semilla.** Los valores de abajo son los que produce C-33/9535 con el orden
   actual de llamadas al RNG en `escenario.py`. Si alguien reordena o inserta una llamada,
   la secuencia pseudoaleatoria se corre y esta prueba falla de inmediato. En el Modulo 3
   ese error paso inadvertido hasta quedar commiteado; aqui no puede.

    uv run python smoke_test.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
import sys

from config_caso import BD, CASO_ID, SEMILLA, encabezado_ejecucion
from escenario import construir_escenario

# Valores esperados del escenario C-33 / 9535 (ver docs/escenario_fijado.txt)
UMBRALES_SCANIA = (105.0, 2.20, 4.5)
B14_TEMP = 104.1
B05_KM_DESDE_SERVICIO = 23290
TOTALES = {"unidades": 10, "lecturas": 30, "ordenes": 6}

fallos: list[str] = []


def comprobar(nombre: str, obtenido: object, esperado: object) -> None:
    ok = obtenido == esperado
    print(f"  [{'ok ' if ok else 'FALLO'}] {nombre}: {obtenido!r}" + ("" if ok else f" != {esperado!r}"))
    if not ok:
        fallos.append(nombre)


def main() -> int:
    print(encabezado_ejecucion())
    print("\n1. Identidad del caso")
    comprobar("CASO_ID", CASO_ID, "C-33")
    comprobar("SEMILLA", SEMILLA, 9535)

    print("\n2. Escenario generado por la semilla")
    escenario = construir_escenario()
    umbrales = escenario.umbrales["M-SCA-K410"]
    comprobar(
        "umbrales Scania (temp, presion, vibracion)",
        (umbrales.temp_critica_c, umbrales.presion_min_bar, umbrales.vibracion_max_mm_s),
        UMBRALES_SCANIA,
    )
    comprobar("ultima temperatura de B-14", escenario.ultima_lectura("B-14").temp_refrigerante_c, B14_TEMP)
    comprobar("km desde servicio de B-05", escenario.mantenimiento["B-05"].km_desde_servicio, B05_KM_DESDE_SERVICIO)
    comprobar("B-05 con servicio vencido", escenario.mantenimiento["B-05"].servicio_vencido, True)
    comprobar(
        "B-23 con orden abierta de sobrecalentamiento",
        [orden.tipo_falla for orden in escenario.ordenes_abiertas("B-23")],
        ["SOBRECALENTAMIENTO"],
    )
    comprobar("unidades", len(escenario.unidades), TOTALES["unidades"])
    comprobar("lecturas de telemetria", len(escenario.telemetria), TOTALES["lecturas"])
    comprobar("ordenes abiertas", len(escenario.ordenes), TOTALES["ordenes"])

    print("\n3. Base de datos")
    if not BD.exists():
        print(f"  [FALLO] no existe {BD}. Ejecuta: uv run python cargar_datos.py")
        fallos.append("base de datos")
    else:
        conexion = sqlite3.connect(BD)
        try:
            comprobar(
                "filas en unidades",
                conexion.execute("SELECT COUNT(*) FROM unidades").fetchone()[0],
                TOTALES["unidades"],
            )
            comprobar(
                "B-09 en observacion por orden de frenos",
                conexion.execute(
                    "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", ("B-09",)
                ).fetchone()[0],
                "EN_OBSERVACION",
            )
        finally:
            conexion.close()

    print("\n4. Validaciones de percepcion (sin llamar al proveedor)")
    from percepcion.validaciones import ErrorValidacion, validar_audio, validar_imagen

    esperados = [
        ("audio", "data/media/invalido_texto.wav", "NO_SE_PUEDE_ABRIR"),
        ("audio", "data/media/no_existe.mp3", "NO_EXISTE"),
        ("imagen", "data/media/invalido_texto.jpg", "NO_SE_PUEDE_ABRIR"),
        ("imagen", "data/media/invalido_chica.png", "RESOLUCION_INSUFICIENTE"),
        ("imagen", "data/media/invalido_vacio.jpg", "ARCHIVO_VACIO"),
        ("imagen", "data/media/invalido_formato.bmp", "EXTENSION_NO_SOPORTADA"),
    ]
    for tipo, ruta, codigo_esperado in esperados:
        if codigo_esperado != "NO_EXISTE" and not Path(ruta).exists():
            print(f"  [--- ] falta el fixture {ruta}: uv run python generar_media.py --fixtures")
            continue
        validar = validar_audio if tipo == "audio" else validar_imagen
        try:
            validar(ruta)
            comprobar(f"{tipo} {Path(ruta).name}", "SIN_ERROR", codigo_esperado)
        except ErrorValidacion as error:
            comprobar(f"{tipo} {Path(ruta).name}", error.codigo, codigo_esperado)

    print()
    if fallos:
        print(f"SMOKE TEST FALLIDO: {len(fallos)} comprobacion(es) -> {', '.join(fallos)}")
        return 1
    print("SMOKE TEST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
