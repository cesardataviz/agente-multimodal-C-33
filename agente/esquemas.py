"""Contratos del agente.

Dos objetos distintos a proposito:

    PropuestaAgente  lo que dice el MODELO           (probabilistico, puede equivocarse)
    DecisionFinal    lo que decide la POLITICA       (determinista, auditable)

Mezclarlos seria perder la frontera que el enunciado pide marcar entre inferencia y
accion. El `InformeTecnico` los junta sin confundirlos y es lo que se guarda en la traza.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Accion = Literal["LIBERAR", "PROGRAMAR", "INMOVILIZAR", "NO_DECIDIR"]
Severidad = Literal["BAJA", "MEDIA", "ALTA", "CRITICA"]

# Orden para poder comparar y escalar. La politica nunca baja de nivel, solo sube.
ORDEN_SEVERIDAD: dict[str, int] = {"BAJA": 0, "MEDIA": 1, "ALTA": 2, "CRITICA": 3}
ORDEN_ACCION: dict[str, int] = {"LIBERAR": 0, "PROGRAMAR": 1, "INMOVILIZAR": 2}


class LecturaAudio(BaseModel):
    """Lo que el modelo entendio del reporte hablado, normalizado para poder compararlo."""

    hay_reporte: bool = Field(description="false si no hubo audio utilizable")
    sintoma_principal: str = ""
    sistema_implicado: str = Field(
        default="NINGUNO",
        description="motor, frenos, rodaje, electrico, chasis o NINGUNO",
    )
    sugiere_falla: bool = Field(
        default=False, description="true si el mecanico describe algo anormal"
    )
    urgencia_percibida: Literal["BAJA", "MEDIA", "ALTA", "NINGUNA"] = "NINGUNA"


class PropuestaAgente(BaseModel):
    """Salida estructurada del MODELO. Es una propuesta, no una decision."""

    lectura_audio: LecturaAudio
    inferencia: str = Field(description="conclusion en una o dos frases")
    severidad_propuesta: Severidad
    accion_propuesta: Accion
    fuentes_que_sostienen: list[str] = Field(
        default_factory=list, description="audio, imagen, telemetria, dato_maestro, memoria"
    )
    confianza: float = Field(ge=0.0, le=1.0)
    mensaje_para_mecanico: str


class Discrepancia(BaseModel):
    """Contradiccion entre dos fuentes, detectada por regla en Python."""

    codigo: str
    fuentes: list[str]
    detalle: str
    autoridad: str = Field(description="que fuente manda en este conflicto y por que")


class DecisionFinal(BaseModel):
    """Lo que el sistema decide de verdad. Determinista y explicable regla por regla."""

    accion: Accion
    severidad: Severidad
    requiere_aprobacion: bool
    tipo_falla: str | None = Field(
        default=None,
        description="del catalogo del taller, para la orden de trabajo; None si no se pudo clasificar",
    )
    motivos: list[str] = Field(
        default_factory=list, description="cada regla que intervino, en orden"
    )
    discrepancias: list[Discrepancia] = Field(default_factory=list)
    confianza: float = 0.0
    modificada_por_politica: bool = False
    modificada_por_memoria: bool = False


class InformeTecnico(BaseModel):
    """Lo que se muestra, se guarda en memoria y se escribe en la traza."""

    run_id: str
    caso_id: str
    semilla: int
    unidad_id: str
    momento: str
    version_instrucciones: str
    propuesta: PropuestaAgente | None = None
    decision: DecisionFinal
    fuentes_disponibles: list[str] = Field(default_factory=list)
    fuentes_ausentes: list[str] = Field(default_factory=list)
    latencia_agente_ms: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    codigo_error: str | None = None
    error: str | None = None
