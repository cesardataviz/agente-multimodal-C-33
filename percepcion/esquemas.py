"""Contratos tipados de la capa de PERCEPCION.

La percepcion es evidencia, no verdad: todo lo que sale de aqui lleva **confianza
explicita** y puede venir con `ok=False`. Ningun modulo posterior debe asumir que una
transcripcion o un hallazgo visual son correctos.

Por eso el agente (Hito 4) recibe estos objetos y no cadenas de texto: necesita saber
cuanto vale cada fuente antes de combinarlas.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Lo que la vision PUEDE reportar. Es un catalogo cerrado a proposito: si el modelo ve
# algo fuera de esta lista, debe decir FUERA_DE_DOMINIO en vez de inventar una categoria.
TipoEvidencia = Literal[
    "FUGA_ACEITE",
    "FUGA_REFRIGERANTE",
    "FLUIDO_NO_IDENTIFICADO",  # hay liquido, pero no se puede decir cual (prompt v2)
    "DESGASTE_NEUMATICO",
    "CORREA_DANADA",
    "DANO_ESTRUCTURAL",
    "SIN_HALLAZGO",
    "NO_INTERPRETABLE",
    "FUERA_DE_DOMINIO",
]


class SenalesSTT(BaseModel):
    """Senales que devuelve el modelo de transcripcion, no un numero inventado."""

    prob_media: float = Field(description="media de exp(avg_logprob) por segmento")
    no_speech_max: float = Field(description="maxima probabilidad de 'no hay habla'")
    segmentos: int = 0


class Transcripcion(BaseModel):
    """PERCEPCION · audio -> texto."""

    fuente: Literal["audio"] = "audio"
    ok: bool
    archivo: str | None = None
    texto: str = ""
    idioma: str | None = None
    duracion_s: float | None = None
    confianza: float = 0.0
    senales: SenalesSTT | None = None
    latencia_ms: int = 0
    # Cuando el resultado viene del cache, `latencia_ms` es lo que costo LEER EL CACHE y
    # este campo guarda lo que costo la llamada original. Mezclarlos falsearia la
    # observabilidad: diria que una etapa tardo 15 s cuando en realidad tardo 2 ms.
    latencia_original_ms: int = 0
    desde_cache: bool = False
    codigo_error: str | None = None
    error: str | None = None


class LecturaVisualModelo(BaseModel):
    """Lo que devuelve el modelo de vision (salida estructurada).

    Deliberadamente NO incluye severidad ni accion: la vision describe lo que ve,
    no decide que hacer con la unidad. Eso es del agente, y la accion del humano.
    """

    componente: str = Field(description="componente o zona que se ve en la foto")
    escena: str = Field(description="descripcion neutra de la foto, antes de clasificar nada")
    tipo_evidencia: TipoEvidencia
    descripcion: str = Field(description="solo lo observable, sin diagnosticar la causa")
    evidencia_observada: list[str] = Field(
        default_factory=list,
        description="hechos visibles concretos que sostienen la clasificacion (color, brillo, "
        "extension, punto de goteo). Vacio si es SIN_HALLAZGO",
    )
    alternativas_descartadas: str = Field(
        default="",
        description="que otras explicaciones se consideraron y por que se descartaron",
    )
    confianza: float = Field(ge=0.0, le=1.0, description="confianza del modelo en su lectura")
    legible: bool = Field(description="si la foto permite concluir algo")
    motivo_no_legible: str | None = Field(
        default=None, description="desenfoque, oscuridad, encuadre, etc."
    )


class HallazgoVisual(BaseModel):
    """PERCEPCION · imagen -> hallazgo.

    `confianza` la informa el modelo (autoevaluacion, poco fiable por si sola) y
    `calidad_imagen` se calcula en Python sobre los pixeles. `confianza_ajustada` combina
    las dos: una foto borrosa no puede sostener una afirmacion segura aunque el modelo
    diga que esta seguro.
    """

    fuente: Literal["imagen"] = "imagen"
    ok: bool
    archivo: str | None = None
    componente: str = ""
    escena: str = ""
    tipo_evidencia: TipoEvidencia = "NO_INTERPRETABLE"
    descripcion: str = ""
    evidencia_observada: list[str] = Field(default_factory=list)
    alternativas_descartadas: str = ""
    confianza: float = 0.0
    calidad_imagen: float = 0.0
    factor_calidad: float = 1.0
    confianza_ajustada: float = 0.0
    legible: bool = False
    motivo_no_legible: str | None = None
    ancho: int | None = None
    alto: int | None = None
    latencia_ms: int = 0
    latencia_original_ms: int = 0  # ver nota en Transcripcion
    desde_cache: bool = False
    codigo_error: str | None = None
    error: str | None = None


class Percepcion(BaseModel):
    """Paquete de percepcion que recibe el agente, con su grado de degradacion.

    El sistema NO se cae cuando falta una fuente: sigue con las que tiene, lo declara
    y baja la confianza. Es el requisito de "degradacion controlada" del enunciado.
    """

    audio: Transcripcion | None = None
    imagen: HallazgoVisual | None = None
    fuentes_ok: list[str] = Field(default_factory=list)
    fuentes_faltantes: list[str] = Field(default_factory=list)
    fuentes_con_error: list[str] = Field(default_factory=list)
    degradado: bool = False
    confianza_percepcion: float = 0.0
    latencia_total_ms: int = 0

    def resumen(self) -> str:
        partes = [f"ok={','.join(self.fuentes_ok) or '-'}"]
        if self.fuentes_faltantes:
            partes.append(f"faltan={','.join(self.fuentes_faltantes)}")
        if self.fuentes_con_error:
            partes.append(f"error={','.join(self.fuentes_con_error)}")
        partes.append(f"confianza={self.confianza_percepcion:.2f}")
        if self.degradado:
            partes.append("DEGRADADO")
        return " | ".join(partes)
