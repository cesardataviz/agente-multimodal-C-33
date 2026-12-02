"""Observabilidad: una linea JSON por evento, en `trazas/ejecuciones.jsonl`.

Que se registra y por que (el enunciado pide un minimo; aqui esta cubierto y ampliado):

    obligatorio                         donde
    ----------------------------------  ------------------------------------------
    latencia total                      traza.latencia_total_ms
    latencia de dos o mas etapas        traza.etapas (STT, vision, tools, agente)
    tools usadas con argumentos         traza.tools[].argumentos
    resultado de cada tool              traza.tools[].ok / codigo_error
    errores                             traza.errores y el codigo de cada etapa
    resultado del HITL                  evento de tipo "hitl" con el mismo run_id

    deseable
    ----------------------------------  ------------------------------------------
    tokens y costo aproximado           traza.tokens_* y traza.costo_usd
    tracing con id por ejecucion        run_id en todos los eventos
    metricas agregadas                  metricas.py (p95, tasas)

DOS DECISIONES DE FORMATO

1. **Append-only.** Nunca se reescribe una linea. El resultado del HITL llega minutos u
   horas despues de la ejecucion, asi que se escribe como un evento aparte con el mismo
   `run_id`. Quien lea las trazas une por ese id. Reescribir la linea original perderia
   el momento en que se tomo cada decision, que es justo lo que se quiere auditar.

2. **Que NO entra en la traza.** Ni la clave de API, ni el audio o la imagen en crudo, ni
   el prompt completo del agente (es largo y se puede reconstruir). Si entra el texto
   transcrito, porque sin el no se puede diagnosticar una decision equivocada; es una
   nota de voz operativa sobre un bus, no un dato personal.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

import config_caso


class Etapa(BaseModel):
    nombre: str
    latencia_ms: int = 0
    ok: bool = True
    detalle: str | None = None
    desde_cache: bool = False


class LlamadaTool(BaseModel):
    tool: str
    argumentos: dict[str, Any] = Field(default_factory=dict)
    ok: bool = True
    codigo_error: str | None = None
    latencia_ms: int = 0
    resultado: str | None = Field(default=None, description="resumen del resultado, no el objeto")


class Traza(BaseModel):
    tipo: str = "ejecucion"
    run_id: str
    caso_id: str = config_caso.CASO_ID
    semilla: int = config_caso.SEMILLA
    momento: str = ""
    unidad_id: str = ""
    etapas: list[Etapa] = Field(default_factory=list)
    tools: list[LlamadaTool] = Field(default_factory=list)
    fuentes_ok: list[str] = Field(default_factory=list)
    fuentes_ausentes: list[str] = Field(default_factory=list)
    percepcion_degradada: bool = False
    transcripcion: str | None = None
    tipo_evidencia_visual: str | None = None
    accion_propuesta: str | None = None
    accion_final: str | None = None
    severidad: str | None = None
    confianza: float = 0.0
    discrepancias: list[str] = Field(default_factory=list)
    requiere_aprobacion: bool = False
    version_instrucciones: str | None = None
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_total_ms: int = 0
    errores: list[str] = Field(default_factory=list)


class EventoHITL(BaseModel):
    """Lo que paso con la aprobacion humana. Llega despues y se une por `run_id`."""

    tipo: str = "hitl"
    run_id: str
    caso_id: str = config_caso.CASO_ID
    semilla: int = config_caso.SEMILLA
    momento: str = ""
    unidad_id: str = ""
    estado: str = Field(description="SOLICITADA | APROBADA | RECHAZADA | TIMEOUT")
    quien: str = ""
    comentario: str = ""
    espera_min: float | None = Field(default=None, description="minutos entre la solicitud y la respuesta")
    accion: str | None = None
    orden_id: str | None = None
    estado_unidad: str | None = None
    efecto: str | None = None


def escribir(evento: BaseModel, archivo: Path | None = None) -> None:
    destino = archivo or config_caso.TRAZAS_JSONL
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("a", encoding="utf-8") as salida:
        salida.write(evento.model_dump_json() + "\n")


def leer(archivo: Path | None = None) -> list[dict]:
    origen = archivo or config_caso.TRAZAS_JSONL
    if not origen.exists():
        return []
    eventos = []
    for linea in origen.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        try:
            eventos.append(json.loads(linea))
        except json.JSONDecodeError:
            continue  # una linea corrupta no invalida el resto del archivo
    return eventos


def construir_traza(
    run_id: str,
    unidad_id: str,
    momento: str,
    percepcion,
    ficha,
    telemetria,
    informe=None,
) -> Traza:
    """Arma la traza con lo que ya midio cada modulo. No vuelve a medir nada."""
    traza = Traza(
        run_id=run_id,
        momento=momento or datetime.now().isoformat(timespec="seconds"),
        unidad_id=unidad_id,
        fuentes_ok=list(percepcion.fuentes_ok),
        fuentes_ausentes=list(percepcion.fuentes_faltantes) + list(percepcion.fuentes_con_error),
        percepcion_degradada=percepcion.degradado,
    )

    if percepcion.audio is not None:
        traza.etapas.append(
            Etapa(
                nombre="stt",
                latencia_ms=percepcion.audio.latencia_ms,
                ok=percepcion.audio.ok,
                detalle=percepcion.audio.codigo_error,
                desde_cache=percepcion.audio.desde_cache,
            )
        )
        if percepcion.audio.ok:
            traza.transcripcion = percepcion.audio.texto
        else:
            traza.errores.append(f"stt:{percepcion.audio.codigo_error}")

    if percepcion.imagen is not None:
        traza.etapas.append(
            Etapa(
                nombre="vision",
                latencia_ms=percepcion.imagen.latencia_ms,
                ok=percepcion.imagen.ok,
                detalle=percepcion.imagen.codigo_error,
                desde_cache=percepcion.imagen.desde_cache,
            )
        )
        if percepcion.imagen.ok:
            traza.tipo_evidencia_visual = percepcion.imagen.tipo_evidencia
        else:
            traza.errores.append(f"vision:{percepcion.imagen.codigo_error}")

    for resultado, resumen in (
        (ficha, f"estado {ficha.estado_operativo}, {len(ficha.ordenes_abiertas)} ordenes abiertas"),
        (
            telemetria,
            f"magnitud {telemetria.magnitud_maxima}" if telemetria.ok else telemetria.codigo_error,
        ),
    ):
        traza.tools.append(
            LlamadaTool(
                tool=resultado.tool,
                argumentos=resultado.argumentos,
                ok=resultado.ok,
                codigo_error=resultado.codigo_error,
                latencia_ms=resultado.latencia_ms,
                resultado=resumen if resultado.ok else None,
            )
        )
        if not resultado.ok:
            traza.errores.append(f"{resultado.tool}:{resultado.codigo_error}")

    if informe is not None:
        traza.etapas.append(
            Etapa(
                nombre="agente",
                latencia_ms=informe.latencia_agente_ms,
                ok=informe.codigo_error is None,
                detalle=informe.codigo_error,
            )
        )
        if informe.codigo_error:
            traza.errores.append(f"agente:{informe.codigo_error}")
        if informe.propuesta:
            traza.accion_propuesta = informe.propuesta.accion_propuesta
        traza.accion_final = informe.decision.accion
        traza.severidad = informe.decision.severidad
        traza.confianza = informe.decision.confianza
        traza.discrepancias = [d.codigo for d in informe.decision.discrepancias]
        traza.requiere_aprobacion = informe.decision.requiere_aprobacion
        traza.version_instrucciones = informe.version_instrucciones
        traza.tokens_entrada = informe.tokens_entrada
        traza.tokens_salida = informe.tokens_salida
        traza.costo_usd = informe.costo_usd

    traza.latencia_total_ms = sum(etapa.latencia_ms for etapa in traza.etapas) + sum(
        llamada.latencia_ms for llamada in traza.tools
    )
    return traza


if __name__ == "__main__":
    eventos = leer()
    print(config_caso.encabezado_ejecucion())
    print(f"{len(eventos)} eventos en {config_caso.TRAZAS_JSONL}\n")
    for evento in eventos[-15:]:
        if evento.get("tipo") == "hitl":
            print(
                f"  {evento['momento']} HITL      {evento['run_id']:<14} {evento['unidad_id']:<6} "
                f"{evento['estado']:<10} {evento.get('quien', '')}"
            )
        else:
            print(
                f"  {evento['momento']} ejecucion {evento['run_id']:<14} {evento['unidad_id']:<6} "
                f"{str(evento.get('accion_final')):<12} {evento['latencia_total_ms']:>6} ms "
                f"{'ERROR' if evento.get('errores') else ''}"
            )
