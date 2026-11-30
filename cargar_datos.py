"""cargar_datos.py — reconstruye `data/flota.db` desde el catalogo CSV + la semilla.

La base de datos es la fuente de DATO MAESTRO del sistema: lo que el agente consulta
por tool y lo que tiene autoridad sobre lo que ve la camara.

Se ejecuta de forma EXPLICITA (no al arrancar el agente), porque borra y reconstruye
las tablas: si se reconstruyera en cada ejecucion, se perderian las ordenes de trabajo
que crea el agente y no se podria verificar el efecto persistente de la tool de accion.

    uv run python cargar_datos.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config_caso import BD, CASO_ID, SEMILLA, encabezado_ejecucion
from escenario import (
    Escenario,
    alertas_telemetria,
    construir_escenario,
    criticidad,
    estado_operativo_inicial,
)

ESQUEMA = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS asignaciones;
DROP TABLE IF EXISTS ordenes_trabajo;
DROP TABLE IF EXISTS mantenimiento;
DROP TABLE IF EXISTS telemetria;
DROP TABLE IF EXISTS umbrales;
DROP TABLE IF EXISTS tipos_falla;
DROP TABLE IF EXISTS unidades;
DROP TABLE IF EXISTS rutas;
DROP TABLE IF EXISTS modelos;

-- ---------- catalogo (estable, viene de los CSV) ----------
CREATE TABLE modelos (
    modelo_id             TEXT PRIMARY KEY,
    marca                 TEXT NOT NULL,
    modelo                TEXT NOT NULL,
    tipo_motor            TEXT NOT NULL,
    intervalo_servicio_km INTEGER NOT NULL
);

CREATE TABLE rutas (
    ruta_id    TEXT PRIMARY KEY,
    origen     TEXT NOT NULL,
    destino    TEXT NOT NULL,
    km         INTEGER NOT NULL,
    duracion_h REAL NOT NULL,
    perfil     TEXT NOT NULL
);

CREATE TABLE unidades (
    unidad_id        TEXT PRIMARY KEY,
    modelo_id        TEXT NOT NULL REFERENCES modelos(modelo_id),
    anio             INTEGER NOT NULL,
    asientos         INTEGER NOT NULL,
    km_total         INTEGER NOT NULL,
    estado_operativo TEXT NOT NULL
);

CREATE TABLE tipos_falla (
    tipo_falla         TEXT PRIMARY KEY,
    sistema            TEXT NOT NULL,
    descripcion        TEXT NOT NULL,
    severidad_base     TEXT NOT NULL,
    inmoviliza_siempre INTEGER NOT NULL
);

-- ---------- estado generado por la SEMILLA ----------
CREATE TABLE umbrales (                      -- ELEMENTO 2
    modelo_id          TEXT PRIMARY KEY REFERENCES modelos(modelo_id),
    temp_critica_c     REAL NOT NULL,
    presion_min_bar    REAL NOT NULL,
    vibracion_max_mm_s REAL NOT NULL
);

CREATE TABLE telemetria (                    -- ELEMENTO 1
    unidad_id           TEXT NOT NULL REFERENCES unidades(unidad_id),
    momento             TEXT NOT NULL,
    temp_refrigerante_c REAL NOT NULL,
    presion_aceite_bar  REAL NOT NULL,
    vibracion_mm_s      REAL NOT NULL,
    PRIMARY KEY (unidad_id, momento)
);

CREATE TABLE mantenimiento (                 -- ELEMENTO 3
    unidad_id             TEXT PRIMARY KEY REFERENCES unidades(unidad_id),
    km_total              INTEGER NOT NULL,
    km_desde_servicio     INTEGER NOT NULL,
    intervalo_servicio_km INTEGER NOT NULL,
    servicio_vencido      INTEGER NOT NULL
);

CREATE TABLE ordenes_trabajo (               -- ELEMENTO 3 + escrituras del agente
    orden_id       TEXT PRIMARY KEY,
    unidad_id      TEXT NOT NULL REFERENCES unidades(unidad_id),
    tipo_falla     TEXT NOT NULL REFERENCES tipos_falla(tipo_falla),
    fecha_apertura TEXT NOT NULL,
    estado         TEXT NOT NULL,
    origen         TEXT NOT NULL,            -- HISTORICO | AGENTE
    run_id         TEXT,                     -- idempotencia de la tool de accion (Hito 3)
    detalle        TEXT
);

CREATE TABLE asignaciones (                  -- ELEMENTO 4
    unidad_id             TEXT PRIMARY KEY REFERENCES unidades(unidad_id),
    ruta_id               TEXT NOT NULL REFERENCES rutas(ruta_id),
    hora_salida           TEXT NOT NULL,
    pasajeros_programados INTEGER NOT NULL,
    asientos              INTEGER NOT NULL,
    ocupacion             REAL NOT NULL,
    criticidad            TEXT NOT NULL
);

CREATE INDEX idx_ordenes_unidad ON ordenes_trabajo(unidad_id, estado);
CREATE INDEX idx_telemetria_unidad ON telemetria(unidad_id, momento DESC);
"""


def construir_bd(escenario: Escenario, destino: Path | None = None) -> dict[str, int]:
    """Construye la base en `destino` (por defecto `data/flota.db`).

    El parametro existe para las pruebas: construyen una base temporal y no tocan la
    base real, donde el agente deja ordenes de trabajo que son evidencia.
    """
    destino = destino or BD
    destino.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(destino)
    try:
        conexion.executescript(ESQUEMA)

        conexion.executemany(
            "INSERT INTO modelos VALUES (?, ?, ?, ?, ?)",
            [
                (m.modelo_id, m.marca, m.modelo, m.tipo_motor, m.intervalo_servicio_km)
                for m in escenario.modelos.values()
            ],
        )
        conexion.executemany(
            "INSERT INTO rutas VALUES (?, ?, ?, ?, ?, ?)",
            [
                (r.ruta_id, r.origen, r.destino, r.km, r.duracion_h, r.perfil)
                for r in escenario.rutas.values()
            ],
        )
        conexion.executemany(
            "INSERT INTO tipos_falla VALUES (?, ?, ?, ?, ?)",
            [
                (
                    t.tipo_falla,
                    t.sistema,
                    t.descripcion,
                    t.severidad_base,
                    int(t.inmoviliza_siempre),
                )
                for t in escenario.tipos_falla.values()
            ],
        )
        conexion.executemany(
            "INSERT INTO umbrales VALUES (?, ?, ?, ?)",
            [
                (u.modelo_id, u.temp_critica_c, u.presion_min_bar, u.vibracion_max_mm_s)
                for u in escenario.umbrales.values()
            ],
        )
        # Las unidades se insertan despues de las ordenes en el escenario en memoria,
        # pero antes en la BD: el estado operativo inicial depende de esas ordenes.
        conexion.executemany(
            "INSERT INTO unidades VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    u.unidad_id,
                    u.modelo_id,
                    u.anio,
                    u.asientos,
                    u.km_total,
                    estado_operativo_inicial(escenario, u.unidad_id),
                )
                for u in escenario.unidades.values()
            ],
        )
        conexion.executemany(
            "INSERT INTO telemetria VALUES (?, ?, ?, ?, ?)",
            [
                (
                    lectura.unidad_id,
                    lectura.momento,
                    lectura.temp_refrigerante_c,
                    lectura.presion_aceite_bar,
                    lectura.vibracion_mm_s,
                )
                for lectura in escenario.telemetria
            ],
        )
        conexion.executemany(
            "INSERT INTO mantenimiento VALUES (?, ?, ?, ?, ?)",
            [
                (
                    estado.unidad_id,
                    estado.km_total,
                    estado.km_desde_servicio,
                    estado.intervalo_servicio_km,
                    int(estado.servicio_vencido),
                )
                for estado in escenario.mantenimiento.values()
            ],
        )
        conexion.executemany(
            "INSERT INTO ordenes_trabajo (orden_id, unidad_id, tipo_falla, fecha_apertura,"
            " estado, origen, run_id, detalle) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
            [
                (
                    orden.orden_id,
                    orden.unidad_id,
                    orden.tipo_falla,
                    orden.fecha_apertura,
                    orden.estado,
                    orden.origen,
                )
                for orden in escenario.ordenes
            ],
        )
        conexion.executemany(
            "INSERT INTO asignaciones VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    a.unidad_id,
                    a.ruta_id,
                    a.hora_salida,
                    a.pasajeros_programados,
                    a.asientos,
                    a.ocupacion,
                    criticidad(a, escenario.rutas[a.ruta_id]),
                )
                for a in escenario.asignaciones.values()
            ],
        )
        conexion.commit()

        tablas = [
            "modelos",
            "rutas",
            "unidades",
            "tipos_falla",
            "umbrales",
            "telemetria",
            "mantenimiento",
            "ordenes_trabajo",
            "asignaciones",
        ]
        return {
            tabla: conexion.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
            for tabla in tablas
        }
    finally:
        conexion.close()


def main() -> None:
    escenario = construir_escenario(CASO_ID, SEMILLA)
    conteos = construir_bd(escenario)

    print(encabezado_ejecucion())
    print(f"Base reconstruida: {BD}")
    for tabla, filas in conteos.items():
        print(f"  {tabla:<18} {filas:>4} filas")

    print("\nUnidades que requieren atencion segun el dato maestro y la telemetria:")
    for unidad_id in escenario.unidades:
        estado = estado_operativo_inicial(escenario, unidad_id)
        alertas = alertas_telemetria(
            escenario.ultima_lectura(unidad_id), escenario.umbrales_de(unidad_id)
        )
        vencido = escenario.mantenimiento[unidad_id].servicio_vencido
        if estado != "OPERATIVA" or alertas or vencido:
            motivos = []
            if estado != "OPERATIVA":
                motivos.append(f"estado={estado}")
            if vencido:
                motivos.append("servicio vencido")
            motivos.extend(alertas)
            print(f"  {unidad_id}: {' | '.join(motivos)}")


if __name__ == "__main__":
    main()
