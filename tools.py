"""tools.py — las herramientas del agente, con contrato tipado y manejo de errores.

Tres tools, dos naturalezas distintas:

    consultar_unidad()        LEE dato maestro   · solo lectura · sin efecto
    consultar_telemetria()    LEE evidencia      · solo lectura · sin efecto
    registrar_orden_trabajo() ESCRIBE una accion · efecto persistente · exige aprobacion

Decisiones de diseno que se ven en el codigo:

1. **Minimo privilegio real, no prometido.** Las dos tools de consulta abren SQLite en
   modo `ro` (solo lectura) mediante URI. Si alguna vez intentaran escribir, SQLite las
   rechazaria. No hay ninguna tool que reciba SQL libre: el agente elige QUE preguntar,
   nunca COMO consultarlo.
2. **Los errores viajan dentro del resultado**, como en la percepcion. El agente debe
   poder razonar sobre "la unidad no existe" sin que el programa se caiga.
3. **"No existe" no es lo mismo que "no hay datos".** Una unidad inexistente devuelve
   UNIDAD_NO_EXISTE; una unidad real sin lecturas devuelve SIN_TELEMETRIA. Confundirlas
   fue un error del Modulo 3 y aqui esta separado desde el principio.
4. **La tool de accion no se ejecuta sin aprobacion humana.** El control no esta en la
   interfaz ni en el prompt: esta en la propia herramienta, que es el ultimo punto antes
   del efecto. Un "confirmar" que no detiene la accion no es un control (DECISIONES · D12).
5. **Idempotencia por `run_id`.** Reintentar la misma ejecucion no crea dos ordenes ni
   inmoviliza dos veces: la segunda llamada devuelve `ya_existia=True`.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

import config_caso
from percepcion.cliente import medir

# Estados a los que la tool de accion puede llevar una unidad. No es texto libre.
ESTADOS_PERMITIDOS = ("INMOVILIZADA", "RETENIDA_PREVENTIVA", "EN_OBSERVACION")
SEVERIDADES = ("BAJA", "MEDIA", "ALTA", "CRITICA")


# ---------------------------------------------------------------------------
# Contratos
# ---------------------------------------------------------------------------


class ResultadoTool(BaseModel):
    """Lo que toda tool devuelve, pase lo que pase."""

    tool: str
    ok: bool
    argumentos: dict[str, Any] = Field(default_factory=dict)
    latencia_ms: int = 0
    codigo_error: str | None = None
    error: str | None = None


class OrdenAbierta(BaseModel):
    orden_id: str
    tipo_falla: str
    sistema: str
    severidad_base: str
    inmoviliza_siempre: bool
    fecha_apertura: str
    dias_abierta: int
    origen: str


class Asignacion(BaseModel):
    ruta_id: str
    origen: str
    destino: str
    km: int
    perfil: str
    hora_salida: str
    pasajeros_programados: int
    asientos: int
    ocupacion: float
    criticidad: str


class FichaUnidad(ResultadoTool):
    """DATO MAESTRO. Tiene autoridad sobre lo que ve la camara; puede estar desactualizado."""

    tool: Literal["consultar_unidad"] = "consultar_unidad"
    unidad_id: str | None = None
    marca: str | None = None
    modelo: str | None = None
    anio: int | None = None
    estado_operativo: str | None = None
    km_total: int | None = None
    km_desde_servicio: int | None = None
    intervalo_servicio_km: int | None = None
    servicio_vencido: bool = False
    ordenes_abiertas: list[OrdenAbierta] = Field(default_factory=list)
    asignacion: Asignacion | None = None


class Lectura(BaseModel):
    momento: str
    temp_refrigerante_c: float
    presion_aceite_bar: float
    vibracion_mm_s: float


class Umbrales(BaseModel):
    temp_critica_c: float
    presion_min_bar: float
    vibracion_max_mm_s: float


class AlertaTelemetria(BaseModel):
    """Una alerta con su MAGNITUD, no solo su existencia.

    Pasar el umbral por dos decimas y pasarlo por seis grados no son lo mismo, y sin este
    dato el agente tenia que adivinar la gravedad: en las pruebas trataba igual una
    desviacion marginal que una grave (ver DECISIONES · D16). El margen se calcula en
    unidades fisicas, no en porcentaje: un 5 % sobre una temperatura no significa lo mismo
    que un 5 % sobre una presion.
    """

    variable: str
    valor: float
    umbral: float
    margen: float = Field(description="cuanto se pasa del umbral, en la unidad de la variable")
    magnitud: Literal["MARGINAL", "CLARA", "GRAVE"]
    texto: str


# Hasta donde llega cada magnitud, en unidades fisicas (ver DECISIONES · D16).
ESCALA_ALERTAS = {
    "temperatura": {"unidad": "C", "marginal": 2.0, "clara": 6.0},
    "presion de aceite": {"unidad": "bar", "marginal": 0.15, "clara": 0.40},
    "vibracion": {"unidad": "mm/s", "marginal": 0.5, "clara": 1.5},
}


def _magnitud(variable: str, margen: float) -> str:
    escala = ESCALA_ALERTAS[variable]
    if margen <= escala["marginal"]:
        return "MARGINAL"
    if margen <= escala["clara"]:
        return "CLARA"
    return "GRAVE"


class EstadoTelemetria(ResultadoTool):
    """EVIDENCIA INSTRUMENTAL. Mide el interior del motor; puede estar descalibrada."""

    tool: Literal["consultar_telemetria"] = "consultar_telemetria"
    unidad_id: str | None = None
    ultima: Lectura | None = None
    previas: list[Lectura] = Field(default_factory=list)
    umbrales: Umbrales | None = None
    alertas: list[str] = Field(default_factory=list)
    alertas_detalle: list[AlertaTelemetria] = Field(default_factory=list)
    magnitud_maxima: str | None = None
    en_alerta: bool = False
    tendencia_temp: str | None = Field(
        default=None, description="sube / baja / estable entre la primera y la ultima lectura"
    )


class Aprobacion(BaseModel):
    """Decision de una persona. La produce el modulo de HITL (Hito 5), nunca el agente."""

    aprobado: bool
    quien: str
    momento: str
    comentario: str = ""


class ResultadoOrden(ResultadoTool):
    """ACCION con efecto persistente: crea la orden y cambia el estado de la unidad."""

    tool: Literal["registrar_orden_trabajo"] = "registrar_orden_trabajo"
    orden_id: str | None = None
    unidad_id: str | None = None
    tipo_falla: str | None = None
    ya_existia: bool = False
    estado_anterior: str | None = None
    estado_nuevo: str | None = None
    aprobada_por: str | None = None
    efecto: str | None = None


# ---------------------------------------------------------------------------
# Acceso a la base
# ---------------------------------------------------------------------------


def _conexion_lectura() -> sqlite3.Connection:
    """Abre la base en SOLO LECTURA. Una tool de consulta no puede escribir aunque quiera."""
    conexion = sqlite3.connect(f"file:{config_caso.BD}?mode=ro", uri=True)
    conexion.row_factory = sqlite3.Row
    return conexion


def _conexion_escritura() -> sqlite3.Connection:
    conexion = sqlite3.connect(config_caso.BD)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


def _existe_unidad(conexion: sqlite3.Connection, unidad_id: str) -> bool:
    fila = conexion.execute(
        "SELECT 1 FROM unidades WHERE unidad_id = ?", (unidad_id,)
    ).fetchone()
    return fila is not None


def _dias_desde(fecha: str) -> int:
    try:
        apertura = datetime.fromisoformat(fecha).date()
    except ValueError:
        return -1
    return (config_caso.FECHA_REFERENCIA - apertura).days


# ---------------------------------------------------------------------------
# Tool 1 · consulta de dato maestro
# ---------------------------------------------------------------------------


def consultar_unidad(unidad_id: str) -> FichaUnidad:
    """Devuelve la ficha oficial de la unidad: estado, mantenimiento, ordenes y ruta de hoy.

    Es el DATO MAESTRO del sistema. Todo sale de tablas, nunca de una constante.
    """
    argumentos = {"unidad_id": unidad_id}
    unidad_id = (unidad_id or "").strip().upper()

    try:
        with medir() as marca:
            conexion = _conexion_lectura()
            try:
                if not _existe_unidad(conexion, unidad_id):
                    return FichaUnidad(
                        ok=False,
                        argumentos=argumentos,
                        codigo_error="UNIDAD_NO_EXISTE",
                        error=f"la unidad {unidad_id} no esta en el catalogo de la flota",
                    )

                fila = conexion.execute(
                    """
                    SELECT u.unidad_id, u.anio, u.km_total, u.estado_operativo,
                           mo.marca, mo.modelo,
                           ma.km_desde_servicio, ma.intervalo_servicio_km, ma.servicio_vencido
                      FROM unidades u
                      JOIN modelos mo ON mo.modelo_id = u.modelo_id
                      LEFT JOIN mantenimiento ma ON ma.unidad_id = u.unidad_id
                     WHERE u.unidad_id = ?
                    """,
                    (unidad_id,),
                ).fetchone()

                ordenes = [
                    OrdenAbierta(
                        orden_id=o["orden_id"],
                        tipo_falla=o["tipo_falla"],
                        sistema=o["sistema"],
                        severidad_base=o["severidad_base"],
                        inmoviliza_siempre=bool(o["inmoviliza_siempre"]),
                        fecha_apertura=o["fecha_apertura"],
                        dias_abierta=_dias_desde(o["fecha_apertura"]),
                        origen=o["origen"],
                    )
                    for o in conexion.execute(
                        """
                        SELECT ot.orden_id, ot.tipo_falla, ot.fecha_apertura, ot.origen,
                               tf.sistema, tf.severidad_base, tf.inmoviliza_siempre
                          FROM ordenes_trabajo ot
                          JOIN tipos_falla tf ON tf.tipo_falla = ot.tipo_falla
                         WHERE ot.unidad_id = ? AND ot.estado = 'ABIERTA'
                         ORDER BY ot.fecha_apertura
                        """,
                        (unidad_id,),
                    )
                ]

                asignacion = None
                fila_asignacion = conexion.execute(
                    """
                    SELECT a.ruta_id, a.hora_salida, a.pasajeros_programados, a.asientos,
                           a.ocupacion, a.criticidad, r.origen, r.destino, r.km, r.perfil
                      FROM asignaciones a
                      JOIN rutas r ON r.ruta_id = a.ruta_id
                     WHERE a.unidad_id = ?
                    """,
                    (unidad_id,),
                ).fetchone()
                if fila_asignacion:
                    asignacion = Asignacion(**dict(fila_asignacion))
            finally:
                conexion.close()
    except sqlite3.Error as error:
        return FichaUnidad(
            ok=False,
            argumentos=argumentos,
            codigo_error="BD_NO_DISPONIBLE",
            error=f"{type(error).__name__}: {error}",
        )

    return FichaUnidad(
        ok=True,
        argumentos=argumentos,
        latencia_ms=marca["ms"],
        unidad_id=fila["unidad_id"],
        marca=fila["marca"],
        modelo=fila["modelo"],
        anio=fila["anio"],
        estado_operativo=fila["estado_operativo"],
        km_total=fila["km_total"],
        km_desde_servicio=fila["km_desde_servicio"],
        intervalo_servicio_km=fila["intervalo_servicio_km"],
        servicio_vencido=bool(fila["servicio_vencido"]),
        ordenes_abiertas=ordenes,
        asignacion=asignacion,
    )


# ---------------------------------------------------------------------------
# Tool 2 · consulta de evidencia instrumental
# ---------------------------------------------------------------------------


def consultar_telemetria(unidad_id: str) -> EstadoTelemetria:
    """Ultimas lecturas de la unidad comparadas con los umbrales de SU modelo.

    La comparacion contra los umbrales se hace aqui, en Python: es una regla objetiva y
    no se le pregunta al modelo si 104.1 es mayor que 98.0.
    """
    argumentos = {"unidad_id": unidad_id}
    unidad_id = (unidad_id or "").strip().upper()

    try:
        with medir() as marca:
            conexion = _conexion_lectura()
            try:
                if not _existe_unidad(conexion, unidad_id):
                    return EstadoTelemetria(
                        ok=False,
                        argumentos=argumentos,
                        codigo_error="UNIDAD_NO_EXISTE",
                        error=f"la unidad {unidad_id} no esta en el catalogo de la flota",
                    )

                filas = conexion.execute(
                    """
                    SELECT momento, temp_refrigerante_c, presion_aceite_bar, vibracion_mm_s
                      FROM telemetria
                     WHERE unidad_id = ?
                     ORDER BY momento DESC
                    """,
                    (unidad_id,),
                ).fetchall()

                if not filas:
                    # La unidad existe pero no reporta: no es lo mismo que no existir.
                    # En produccion esto es una alerta por si solo (sensor caido).
                    return EstadoTelemetria(
                        ok=False,
                        argumentos=argumentos,
                        unidad_id=unidad_id,
                        codigo_error="SIN_TELEMETRIA",
                        error=(
                            f"la unidad {unidad_id} existe pero no tiene lecturas registradas: "
                            "puede ser un sensor caido o una unidad recien incorporada"
                        ),
                    )

                fila_umbrales = conexion.execute(
                    """
                    SELECT um.temp_critica_c, um.presion_min_bar, um.vibracion_max_mm_s
                      FROM umbrales um
                      JOIN unidades u ON u.modelo_id = um.modelo_id
                     WHERE u.unidad_id = ?
                    """,
                    (unidad_id,),
                ).fetchone()
            finally:
                conexion.close()
    except sqlite3.Error as error:
        return EstadoTelemetria(
            ok=False,
            argumentos=argumentos,
            codigo_error="BD_NO_DISPONIBLE",
            error=f"{type(error).__name__}: {error}",
        )

    if fila_umbrales is None:
        return EstadoTelemetria(
            ok=False,
            argumentos=argumentos,
            unidad_id=unidad_id,
            codigo_error="SIN_UMBRALES",
            error=f"el modelo de la unidad {unidad_id} no tiene umbrales definidos",
        )

    lecturas = [Lectura(**dict(f)) for f in filas]
    ultima, previas = lecturas[0], lecturas[1:]
    umbrales = Umbrales(**dict(fila_umbrales))

    detalle: list[AlertaTelemetria] = []
    comparaciones = [
        (
            "temperatura",
            ultima.temp_refrigerante_c,
            umbrales.temp_critica_c,
            ultima.temp_refrigerante_c - umbrales.temp_critica_c,
            f"temperatura {ultima.temp_refrigerante_c} C > critica {umbrales.temp_critica_c} C",
        ),
        (
            "presion de aceite",
            ultima.presion_aceite_bar,
            umbrales.presion_min_bar,
            umbrales.presion_min_bar - ultima.presion_aceite_bar,
            f"presion de aceite {ultima.presion_aceite_bar} bar < minima "
            f"{umbrales.presion_min_bar} bar",
        ),
        (
            "vibracion",
            ultima.vibracion_mm_s,
            umbrales.vibracion_max_mm_s,
            ultima.vibracion_mm_s - umbrales.vibracion_max_mm_s,
            f"vibracion {ultima.vibracion_mm_s} mm/s > maxima "
            f"{umbrales.vibracion_max_mm_s} mm/s",
        ),
    ]
    for variable, valor, umbral, margen, texto in comparaciones:
        if margen > 0:
            magnitud = _magnitud(variable, margen)
            unidad = ESCALA_ALERTAS[variable]["unidad"]
            detalle.append(
                AlertaTelemetria(
                    variable=variable,
                    valor=valor,
                    umbral=umbral,
                    margen=round(margen, 2),
                    magnitud=magnitud,
                    texto=f"{texto} (se pasa por {round(margen, 2)} {unidad}: {magnitud})",
                )
            )

    alertas = [alerta.texto for alerta in detalle]
    magnitud_maxima = None
    if detalle:
        orden = {"MARGINAL": 0, "CLARA": 1, "GRAVE": 2}
        magnitud_maxima = max((a.magnitud for a in detalle), key=lambda m: orden[m])

    tendencia = None
    if previas:
        diferencia = ultima.temp_refrigerante_c - previas[-1].temp_refrigerante_c
        tendencia = "sube" if diferencia > 2 else "baja" if diferencia < -2 else "estable"

    return EstadoTelemetria(
        ok=True,
        argumentos=argumentos,
        latencia_ms=marca["ms"],
        unidad_id=unidad_id,
        ultima=ultima,
        previas=previas,
        umbrales=umbrales,
        alertas=alertas,
        alertas_detalle=detalle,
        magnitud_maxima=magnitud_maxima,
        en_alerta=bool(alertas),
        tendencia_temp=tendencia,
    )


# ---------------------------------------------------------------------------
# Tool 3 · accion con efecto persistente
# ---------------------------------------------------------------------------


def registrar_orden_trabajo(
    unidad_id: str,
    tipo_falla: str,
    severidad: str,
    detalle: str,
    run_id: str,
    aprobacion: Aprobacion | None = None,
    nuevo_estado: str = "INMOVILIZADA",
) -> ResultadoOrden:
    """Crea la orden de trabajo y cambia el estado de la unidad. ACCION PROTEGIDA.

    Sin una `Aprobacion` con `aprobado=True` no escribe nada. El control vive aqui, en la
    herramienta, porque es el ultimo punto antes del efecto: si estuviera solo en la
    interfaz, cualquier otro camino al codigo podria saltarselo.

    Las dos escrituras (insertar la orden y cambiar el estado) van en una sola transaccion:
    una unidad inmovilizada sin orden, o una orden sin inmovilizar, serian estados
    inconsistentes en el taller.
    """
    argumentos = {
        "unidad_id": unidad_id,
        "tipo_falla": tipo_falla,
        "severidad": severidad,
        "run_id": run_id,
        "nuevo_estado": nuevo_estado,
    }
    unidad_id = (unidad_id or "").strip().upper()

    if aprobacion is None:
        return ResultadoOrden(
            ok=False,
            argumentos=argumentos,
            codigo_error="FALTA_APROBACION",
            error=(
                "esta accion inmoviliza una unidad con ruta asignada: requiere la "
                "aprobacion del jefe de taller. No se escribio nada."
            ),
        )
    if not aprobacion.aprobado:
        return ResultadoOrden(
            ok=False,
            argumentos=argumentos,
            unidad_id=unidad_id,
            aprobada_por=aprobacion.quien,
            codigo_error="RECHAZADA_POR_HUMANO",
            error=(
                f"{aprobacion.quien} rechazo la accion"
                f"{': ' + aprobacion.comentario if aprobacion.comentario else ''}. "
                "No se escribio nada."
            ),
        )
    if severidad not in SEVERIDADES:
        return ResultadoOrden(
            ok=False,
            argumentos=argumentos,
            codigo_error="SEVERIDAD_INVALIDA",
            error=f"severidad {severidad!r}; validas: {', '.join(SEVERIDADES)}",
        )
    if nuevo_estado not in ESTADOS_PERMITIDOS:
        return ResultadoOrden(
            ok=False,
            argumentos=argumentos,
            codigo_error="ESTADO_INVALIDO",
            error=f"estado {nuevo_estado!r}; validos: {', '.join(ESTADOS_PERMITIDOS)}",
        )

    try:
        with medir() as marca:
            conexion = _conexion_escritura()
            try:
                if not _existe_unidad(conexion, unidad_id):
                    return ResultadoOrden(
                        ok=False,
                        argumentos=argumentos,
                        codigo_error="UNIDAD_NO_EXISTE",
                        error=f"la unidad {unidad_id} no esta en el catalogo de la flota",
                    )

                valido = conexion.execute(
                    "SELECT 1 FROM tipos_falla WHERE tipo_falla = ?", (tipo_falla,)
                ).fetchone()
                if not valido:
                    tipos = [
                        f["tipo_falla"]
                        for f in conexion.execute("SELECT tipo_falla FROM tipos_falla")
                    ]
                    return ResultadoOrden(
                        ok=False,
                        argumentos=argumentos,
                        codigo_error="TIPO_FALLA_INVALIDO",
                        error=f"tipo {tipo_falla!r}; validos: {', '.join(tipos)}",
                    )

                # IDEMPOTENCIA: si esta ejecucion ya creo su orden, no se duplica.
                previa = conexion.execute(
                    "SELECT orden_id FROM ordenes_trabajo WHERE run_id = ? AND unidad_id = ?",
                    (run_id, unidad_id),
                ).fetchone()
                estado_actual = conexion.execute(
                    "SELECT estado_operativo FROM unidades WHERE unidad_id = ?", (unidad_id,)
                ).fetchone()["estado_operativo"]

                if previa:
                    return ResultadoOrden(
                        ok=True,
                        argumentos=argumentos,
                        latencia_ms=marca["ms"],
                        orden_id=previa["orden_id"],
                        unidad_id=unidad_id,
                        tipo_falla=tipo_falla,
                        ya_existia=True,
                        estado_anterior=estado_actual,
                        estado_nuevo=estado_actual,
                        aprobada_por=aprobacion.quien,
                        efecto="ninguno: esta ejecucion ya habia registrado su orden",
                    )

                correlativo = conexion.execute(
                    "SELECT COUNT(*) AS n FROM ordenes_trabajo WHERE unidad_id = ? AND origen = 'AGENTE'",
                    (unidad_id,),
                ).fetchone()["n"]
                orden_id = f"OT-{unidad_id}-A{correlativo + 1}"

                # Las dos escrituras, una sola transaccion.
                with conexion:
                    conexion.execute(
                        """
                        INSERT INTO ordenes_trabajo
                            (orden_id, unidad_id, tipo_falla, fecha_apertura, estado,
                             origen, run_id, detalle)
                        VALUES (?, ?, ?, ?, 'ABIERTA', 'AGENTE', ?, ?)
                        """,
                        (
                            orden_id,
                            unidad_id,
                            tipo_falla,
                            config_caso.FECHA_REFERENCIA.isoformat(),
                            run_id,
                            f"[{severidad}] {detalle} | aprobada por {aprobacion.quien} "
                            f"el {aprobacion.momento}",
                        ),
                    )
                    conexion.execute(
                        "UPDATE unidades SET estado_operativo = ? WHERE unidad_id = ?",
                        (nuevo_estado, unidad_id),
                    )
            finally:
                conexion.close()
    except sqlite3.Error as error:
        return ResultadoOrden(
            ok=False,
            argumentos=argumentos,
            codigo_error="FALLO_ESCRITURA",
            error=f"{type(error).__name__}: {error}",
        )

    return ResultadoOrden(
        ok=True,
        argumentos=argumentos,
        latencia_ms=marca["ms"],
        orden_id=orden_id,
        unidad_id=unidad_id,
        tipo_falla=tipo_falla,
        ya_existia=False,
        estado_anterior=estado_actual,
        estado_nuevo=nuevo_estado,
        aprobada_por=aprobacion.quien,
        efecto=(
            f"orden {orden_id} creada y unidad {unidad_id} de {estado_actual} a {nuevo_estado}"
        ),
    )


# ---------------------------------------------------------------------------
# Catalogo para el agente (Hito 4)
# ---------------------------------------------------------------------------

CATALOGO_TOOLS = [
    {
        "nombre": "consultar_unidad",
        "para_que": "ficha oficial: estado, mantenimiento, ordenes abiertas y ruta de hoy",
        "naturaleza": "lectura de dato maestro, sin efecto",
        "argumentos": {"unidad_id": "str, por ejemplo B-14"},
        "errores": ["UNIDAD_NO_EXISTE", "BD_NO_DISPONIBLE"],
    },
    {
        "nombre": "consultar_telemetria",
        "para_que": "ultimas lecturas comparadas con los umbrales del modelo",
        "naturaleza": "lectura de evidencia instrumental, sin efecto",
        "argumentos": {"unidad_id": "str"},
        "errores": ["UNIDAD_NO_EXISTE", "SIN_TELEMETRIA", "SIN_UMBRALES", "BD_NO_DISPONIBLE"],
    },
    {
        "nombre": "registrar_orden_trabajo",
        "para_que": "crear la orden y cambiar el estado operativo de la unidad",
        "naturaleza": "ACCION con efecto persistente; exige aprobacion humana",
        "argumentos": {
            "unidad_id": "str",
            "tipo_falla": "uno del catalogo tipos_falla",
            "severidad": "BAJA | MEDIA | ALTA | CRITICA",
            "detalle": "str",
            "run_id": "str, identificador de la ejecucion (idempotencia)",
            "aprobacion": "Aprobacion del jefe de taller",
            "nuevo_estado": " | ".join(ESTADOS_PERMITIDOS),
        },
        "errores": [
            "FALTA_APROBACION",
            "RECHAZADA_POR_HUMANO",
            "UNIDAD_NO_EXISTE",
            "TIPO_FALLA_INVALIDO",
            "SEVERIDAD_INVALIDA",
            "ESTADO_INVALIDO",
            "FALLO_ESCRITURA",
        ],
    },
]
