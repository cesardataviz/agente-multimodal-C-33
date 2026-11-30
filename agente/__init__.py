"""Agente multimodal del caso C-33.

    instrucciones.py  ficha e instrucciones VERSIONADAS del agente
    esquemas.py       PropuestaAgente (lo que dice el modelo) y DecisionFinal (lo que vale)
    politica.py       reglas deterministas: autoridad entre fuentes, discrepancias, memoria
    agente.py         arma el contexto, llama al modelo y aplica la politica
"""

from agente.agente import analizar, construir_contexto
from agente.esquemas import DecisionFinal, Discrepancia, InformeTecnico, PropuestaAgente
from agente.instrucciones import FICHA_AGENTE, VERSION_INSTRUCCIONES
from agente.politica import decidir, detectar_discrepancias

__all__ = [
    "DecisionFinal",
    "Discrepancia",
    "FICHA_AGENTE",
    "InformeTecnico",
    "PropuestaAgente",
    "VERSION_INSTRUCCIONES",
    "analizar",
    "construir_contexto",
    "decidir",
    "detectar_discrepancias",
]
