"""escenario.py — AQUI ACTUA LA SEMILLA.

El catalogo (`data/catalogo/*.csv`) es la parte estable del negocio: que unidades
existen, de que modelo son, que rutas opera la empresa. Eso NO lo toca la semilla.

La semilla 9535 genera el *estado* del escenario, que es lo que hace unico este caso.
Cuatro elementos (el enunciado exige al menos tres):

    ELEMENTO 1 · telemetria        -> tres lecturas por unidad (temperatura, presion, vibracion)
    ELEMENTO 2 · umbrales          -> limites de alerta por MODELO de bus
    ELEMENTO 3 · mantenimiento     -> km desde el ultimo servicio y ordenes de trabajo abiertas
    ELEMENTO 4 · asignacion del dia-> ruta y pasajeros programados -> criticidad (= costo del error)

IMPORTANTE · ORDEN DE LAS LLAMADAS AL RNG
Un unico `random.Random(SEMILLA)` alimenta los cuatro elementos en el orden de arriba.
La secuencia pseudoaleatoria es fija, asi que **reordenar o insertar llamadas cambia
todos los valores posteriores**. Si alguna vez hay que agregar un elemento nuevo, va al
final; nunca en medio.

Lo que decide la semilla son DATOS (lecturas, umbrales, km, pasajeros).
Lo que decide el negocio son REGLAS en Python (`servicio_vencido`, `criticidad`):
se calculan a partir de esos datos y no se delegan nunca al LLM.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from config_caso import CASO_ID, DIR_CATALOGO, FECHA_REFERENCIA, SEMILLA

# ---------------------------------------------------------------------------
# Rangos del escenario (de donde elige la semilla)
# ---------------------------------------------------------------------------

# ELEMENTO 1 · telemetria
TEMP_RANGO = (78.0, 108.0)      # grados C del refrigerante
PRESION_RANGO = (1.40, 3.20)    # bar de presion de aceite
VIBRACION_RANGO = (1.5, 7.0)    # mm/s RMS
LECTURAS_POR_UNIDAD = 3
MINUTOS_ANTES = (120, 60, 5)    # las tres lecturas son de hoy, antes de la salida

# ELEMENTO 2 · umbrales por modelo
TEMP_CRITICA_OPCIONES = (98.0, 102.0, 105.0)
PRESION_MIN_OPCIONES = (1.80, 2.00, 2.20)
VIBRACION_MAX_OPCIONES = (4.5, 5.5, 6.5)

# ELEMENTO 3 · mantenimiento
ORDENES_POSIBLES = (0, 1, 2)
ORDENES_PESOS = (55, 33, 12)    # la mayoria de unidades sin ordenes abiertas
DIAS_ATRAS_ORDEN = (1, 20)

# ELEMENTO 4 · asignacion del dia
HORA_SALIDA = 6                 # las unidades salen a las 06:00
OCUPACION_ALTA = 0.80           # regla de negocio, no sorteo


# ---------------------------------------------------------------------------
# Estructuras
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Modelo:
    modelo_id: str
    marca: str
    modelo: str
    tipo_motor: str
    intervalo_servicio_km: int


@dataclass(frozen=True)
class Unidad:
    unidad_id: str
    modelo_id: str
    anio: int
    asientos: int
    km_total: int


@dataclass(frozen=True)
class Ruta:
    ruta_id: str
    origen: str
    destino: str
    km: int
    duracion_h: float
    perfil: str


@dataclass(frozen=True)
class TipoFalla:
    tipo_falla: str
    sistema: str
    descripcion: str
    severidad_base: str
    inmoviliza_siempre: bool


@dataclass(frozen=True)
class Umbrales:
    """ELEMENTO 2. Limites por modelo: un Hino no tolera lo mismo que un Scania."""

    modelo_id: str
    temp_critica_c: float
    presion_min_bar: float
    vibracion_max_mm_s: float


@dataclass(frozen=True)
class Lectura:
    """ELEMENTO 1. Evidencia instrumental: puede estar descalibrada o atrasada."""

    unidad_id: str
    momento: str
    temp_refrigerante_c: float
    presion_aceite_bar: float
    vibracion_mm_s: float


@dataclass(frozen=True)
class OrdenTrabajo:
    """ELEMENTO 3 (parte). Dato maestro: tiene autoridad sobre lo que ve la camara."""

    orden_id: str
    unidad_id: str
    tipo_falla: str
    fecha_apertura: str
    estado: str
    origen: str


@dataclass(frozen=True)
class EstadoMantenimiento:
    """ELEMENTO 3. Dato maestro del taller."""

    unidad_id: str
    km_total: int
    km_desde_servicio: int
    intervalo_servicio_km: int

    @property
    def servicio_vencido(self) -> bool:
        """REGLA de negocio (no sorteo): el servicio ya se paso del intervalo."""
        return self.km_desde_servicio > self.intervalo_servicio_km


@dataclass(frozen=True)
class Asignacion:
    """ELEMENTO 4. Define el costo del error: a quien afecta inmovilizar esta unidad."""

    unidad_id: str
    ruta_id: str
    hora_salida: str
    pasajeros_programados: int
    asientos: int

    @property
    def ocupacion(self) -> float:
        return round(self.pasajeros_programados / self.asientos, 2)


@dataclass
class Escenario:
    caso_id: str
    semilla: int
    fecha_referencia: date
    modelos: dict[str, Modelo]
    unidades: dict[str, Unidad]
    rutas: dict[str, Ruta]
    tipos_falla: dict[str, TipoFalla]
    umbrales: dict[str, Umbrales] = field(default_factory=dict)
    telemetria: list[Lectura] = field(default_factory=list)
    mantenimiento: dict[str, EstadoMantenimiento] = field(default_factory=dict)
    ordenes: list[OrdenTrabajo] = field(default_factory=list)
    asignaciones: dict[str, Asignacion] = field(default_factory=dict)

    def umbrales_de(self, unidad_id: str) -> Umbrales:
        return self.umbrales[self.unidades[unidad_id].modelo_id]

    def ultima_lectura(self, unidad_id: str) -> Lectura:
        lecturas = [lectura for lectura in self.telemetria if lectura.unidad_id == unidad_id]
        return max(lecturas, key=lambda lectura: lectura.momento)

    def ordenes_abiertas(self, unidad_id: str) -> list[OrdenTrabajo]:
        return [
            orden
            for orden in self.ordenes
            if orden.unidad_id == unidad_id and orden.estado == "ABIERTA"
        ]


# ---------------------------------------------------------------------------
# Reglas de negocio (deterministas, se calculan; NO las sortea la semilla)
# ---------------------------------------------------------------------------


def criticidad(asignacion: Asignacion, ruta: Ruta) -> str:
    """Cuanto cuesta equivocarse con esta unidad hoy.

    Regla propia: una unidad llena o en ruta de sierra alta es critica, porque
    reprogramarla es caro y porque una falla de motor en altura es mas peligrosa.
    """
    if asignacion.ocupacion >= OCUPACION_ALTA and ruta.perfil == "sierra_alta":
        return "CRITICA"
    if asignacion.ocupacion >= OCUPACION_ALTA or ruta.perfil in ("sierra_alta", "costa_larga"):
        return "ALTA"
    if asignacion.pasajeros_programados > 0:
        return "MEDIA"
    return "BAJA"


def estado_operativo_inicial(escenario: Escenario, unidad_id: str) -> str:
    """Estado con el que la unidad entra al dia (dato maestro del taller).

    Regla propia: una unidad con una orden abierta de un sistema que el catalogo
    marca `inmoviliza_siempre` (frenos) no esta inmovilizada todavia, pero queda
    EN_OBSERVACION: sigue con ruta asignada y requiere revision antes de salir.
    Es una situacion real de taller y el agente debe tomarla en cuenta; no se
    resuelve escondiendola en la carga de datos.

    Estados posibles en el sistema:
      OPERATIVA · EN_OBSERVACION · RETENIDA_PREVENTIVA (timeout del HITL) · INMOVILIZADA
    """
    for orden in escenario.ordenes_abiertas(unidad_id):
        if escenario.tipos_falla[orden.tipo_falla].inmoviliza_siempre:
            return "EN_OBSERVACION"
    return "OPERATIVA"


def alertas_telemetria(lectura: Lectura, umbrales: Umbrales) -> list[str]:
    """Compara la ultima lectura contra los umbrales del modelo. Determinista."""
    alertas: list[str] = []
    if lectura.temp_refrigerante_c > umbrales.temp_critica_c:
        alertas.append(
            f"temperatura {lectura.temp_refrigerante_c} C > critica {umbrales.temp_critica_c} C"
        )
    if lectura.presion_aceite_bar < umbrales.presion_min_bar:
        alertas.append(
            f"presion de aceite {lectura.presion_aceite_bar} bar < minima {umbrales.presion_min_bar} bar"
        )
    if lectura.vibracion_mm_s > umbrales.vibracion_max_mm_s:
        alertas.append(
            f"vibracion {lectura.vibracion_mm_s} mm/s > maxima {umbrales.vibracion_max_mm_s} mm/s"
        )
    return alertas


# ---------------------------------------------------------------------------
# Lectura del catalogo
# ---------------------------------------------------------------------------


def _leer_csv(nombre: str) -> list[dict[str, str]]:
    ruta = DIR_CATALOGO / nombre
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def cargar_catalogo() -> tuple[
    dict[str, Modelo], dict[str, Unidad], dict[str, Ruta], dict[str, TipoFalla]
]:
    modelos = {
        fila["modelo_id"]: Modelo(
            modelo_id=fila["modelo_id"],
            marca=fila["marca"],
            modelo=fila["modelo"],
            tipo_motor=fila["tipo_motor"],
            intervalo_servicio_km=int(fila["intervalo_servicio_km"]),
        )
        for fila in _leer_csv("modelos.csv")
    }
    unidades = {
        fila["unidad_id"]: Unidad(
            unidad_id=fila["unidad_id"],
            modelo_id=fila["modelo_id"],
            anio=int(fila["anio"]),
            asientos=int(fila["asientos"]),
            km_total=int(fila["km_total"]),
        )
        for fila in _leer_csv("unidades.csv")
    }
    rutas = {
        fila["ruta_id"]: Ruta(
            ruta_id=fila["ruta_id"],
            origen=fila["origen"],
            destino=fila["destino"],
            km=int(fila["km"]),
            duracion_h=float(fila["duracion_h"]),
            perfil=fila["perfil"],
        )
        for fila in _leer_csv("rutas.csv")
    }
    tipos = {
        fila["tipo_falla"]: TipoFalla(
            tipo_falla=fila["tipo_falla"],
            sistema=fila["sistema"],
            descripcion=fila["descripcion"],
            severidad_base=fila["severidad_base"],
            inmoviliza_siempre=fila["inmoviliza_siempre"] == "1",
        )
        for fila in _leer_csv("tipos_falla.csv")
    }
    return modelos, unidades, rutas, tipos


# ---------------------------------------------------------------------------
# Construccion del escenario con la semilla
# ---------------------------------------------------------------------------


def construir_escenario(caso_id: str = CASO_ID, semilla: int = SEMILLA) -> Escenario:
    """Unico punto donde la semilla entra al sistema."""
    modelos, unidades, rutas, tipos_falla = cargar_catalogo()
    escenario = Escenario(
        caso_id=caso_id,
        semilla=semilla,
        fecha_referencia=FECHA_REFERENCIA,
        modelos=modelos,
        unidades=unidades,
        rutas=rutas,
        tipos_falla=tipos_falla,
    )

    rng = random.Random(semilla)  # <<< LA SEMILLA
    salida = datetime.combine(FECHA_REFERENCIA, datetime.min.time()).replace(hour=HORA_SALIDA)
    tipos_para_ordenes = sorted(tipos_falla)

    # --- ELEMENTO 1 · telemetria: 3 lecturas por unidad --------------------
    for unidad_id in unidades:
        for minutos in MINUTOS_ANTES:
            momento = (salida - timedelta(minutes=minutos)).isoformat(timespec="minutes")
            escenario.telemetria.append(
                Lectura(
                    unidad_id=unidad_id,
                    momento=momento,
                    temp_refrigerante_c=round(rng.uniform(*TEMP_RANGO), 1),
                    presion_aceite_bar=round(rng.uniform(*PRESION_RANGO), 2),
                    vibracion_mm_s=round(rng.uniform(*VIBRACION_RANGO), 1),
                )
            )

    # --- ELEMENTO 2 · umbrales de alerta por modelo ------------------------
    for modelo_id in modelos:
        escenario.umbrales[modelo_id] = Umbrales(
            modelo_id=modelo_id,
            temp_critica_c=rng.choice(TEMP_CRITICA_OPCIONES),
            presion_min_bar=rng.choice(PRESION_MIN_OPCIONES),
            vibracion_max_mm_s=rng.choice(VIBRACION_MAX_OPCIONES),
        )

    # --- ELEMENTO 3 · mantenimiento: km desde el servicio y ordenes --------
    for unidad_id, unidad in unidades.items():
        intervalo = modelos[unidad.modelo_id].intervalo_servicio_km
        escenario.mantenimiento[unidad_id] = EstadoMantenimiento(
            unidad_id=unidad_id,
            km_total=unidad.km_total,
            km_desde_servicio=rng.randint(2_000, intervalo + 6_000),
            intervalo_servicio_km=intervalo,
        )
        cuantas = rng.choices(ORDENES_POSIBLES, weights=ORDENES_PESOS, k=1)[0]
        for numero in range(1, cuantas + 1):
            tipo = rng.choice(tipos_para_ordenes)
            dias_atras = rng.randint(*DIAS_ATRAS_ORDEN)
            escenario.ordenes.append(
                OrdenTrabajo(
                    orden_id=f"OT-{unidad_id}-{numero}",
                    unidad_id=unidad_id,
                    tipo_falla=tipo,
                    fecha_apertura=(FECHA_REFERENCIA - timedelta(days=dias_atras)).isoformat(),
                    estado="ABIERTA",
                    origen="HISTORICO",
                )
            )

    # --- ELEMENTO 4 · asignacion del dia ----------------------------------
    rutas_ids = sorted(rutas)
    for unidad_id, unidad in unidades.items():
        ruta_id = rng.choice(rutas_ids)
        escenario.asignaciones[unidad_id] = Asignacion(
            unidad_id=unidad_id,
            ruta_id=ruta_id,
            hora_salida=salida.isoformat(timespec="minutes"),
            pasajeros_programados=rng.randint(8, unidad.asientos),
            asientos=unidad.asientos,
        )

    return escenario


# ---------------------------------------------------------------------------
# Informe por consola (evidencia del Hito 1)
# ---------------------------------------------------------------------------


def imprimir_escenario(escenario: Escenario) -> None:
    print(
        f"[{escenario.caso_id} | semilla {escenario.semilla} | "
        f"{escenario.fecha_referencia.isoformat()}]"
    )

    print("\nELEMENTO 2 | umbrales de alerta por modelo")
    print(f"{'modelo':<12} {'marca/modelo':<24} {'temp_crit':>9} {'presion_min':>11} {'vib_max':>8}")
    for umbrales in escenario.umbrales.values():
        modelo = escenario.modelos[umbrales.modelo_id]
        print(
            f"{umbrales.modelo_id:<12} {modelo.marca + ' ' + modelo.modelo:<24} "
            f"{umbrales.temp_critica_c:>9.1f} {umbrales.presion_min_bar:>11.2f} "
            f"{umbrales.vibracion_max_mm_s:>8.1f}"
        )

    print("\nELEMENTOS 1, 3 y 4 | estado por unidad (ultima lectura de telemetria)")
    cabecera = (
        f"{'unidad':<7} {'modelo':<12} {'temp':>6} {'pres':>5} {'vib':>5} "
        f"{'km_serv':>8} {'venc':>5} {'OT':>3} {'ruta':<6} {'pax':>4} {'ocup':>5} "
        f"{'criticidad':<11} alertas"
    )
    print(cabecera)
    for unidad_id in escenario.unidades:
        lectura = escenario.ultima_lectura(unidad_id)
        umbrales = escenario.umbrales_de(unidad_id)
        mantenimiento = escenario.mantenimiento[unidad_id]
        asignacion = escenario.asignaciones[unidad_id]
        ruta = escenario.rutas[asignacion.ruta_id]
        abiertas = escenario.ordenes_abiertas(unidad_id)
        alertas = alertas_telemetria(lectura, umbrales)
        print(
            f"{unidad_id:<7} {escenario.unidades[unidad_id].modelo_id:<12} "
            f"{lectura.temp_refrigerante_c:>6.1f} {lectura.presion_aceite_bar:>5.2f} "
            f"{lectura.vibracion_mm_s:>5.1f} {mantenimiento.km_desde_servicio:>8} "
            f"{'SI' if mantenimiento.servicio_vencido else 'no':>5} {len(abiertas):>3} "
            f"{asignacion.ruta_id:<6} {asignacion.pasajeros_programados:>4} "
            f"{asignacion.ocupacion:>5.2f} {criticidad(asignacion, ruta):<11} "
            f"{'; '.join(alertas) if alertas else '-'}"
        )

    print("\nELEMENTO 3 · ordenes de trabajo abiertas (dato maestro)")
    if not escenario.ordenes:
        print("  (ninguna)")
    for orden in escenario.ordenes:
        print(
            f"  {orden.orden_id:<12} {orden.unidad_id:<6} {orden.tipo_falla:<18} "
            f"abierta {orden.fecha_apertura} ({orden.origen})"
        )

    print(
        f"\nResumen: {len(escenario.unidades)} unidades · "
        f"{len(escenario.telemetria)} lecturas | {len(escenario.ordenes)} ordenes abiertas"
    )


if __name__ == "__main__":
    imprimir_escenario(construir_escenario())
