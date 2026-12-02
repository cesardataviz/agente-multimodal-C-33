# Arquitectura · C-33 · semilla 9535

## Las cuatro categorías

El principio obligatorio del enunciado —**percepción ≠ dato maestro ≠ inferencia ≠
acción**— marcado sobre cada pieza real del código:

| Categoría | Qué es en este sistema | Puede estar… | Dónde vive |
|---|---|---|---|
| 🟦 **Percepción** | nota de voz del mecánico (STT) · foto del componente (visión) | **equivocada** | `percepcion/stt.py`, `percepcion/vision.py` |
| 🟨 **Evidencia instrumental** | temperatura, presión de aceite y vibración | **descalibrada o atrasada** | `tools.py · consultar_telemetria()` |
| 🟩 **Dato maestro** | ficha de la unidad: estado, km, órdenes abiertas, ruta y pasajeros | **desactualizado**, pero tiene **autoridad** | `tools.py · consultar_unidad()` → SQLite |
| 🟧 **Inferencia** | conclusión del agente, con confianza explícita | **incierta** | `agente/agente.py` |
| 🟥 **Acción** | crear la orden y cambiar el estado operativo | **cara si se equivoca** → protegida por HITL | `tools.py · registrar_orden_trabajo()` |

> La telemetría se separa del dato maestro a propósito. Son números, pero son una
> **medición**, no un registro con autoridad administrativa: un sensor puede estar
> descalibrado y eso no cambia lo que el taller tiene anotado.

## Diagrama

```mermaid
flowchart TB
    subgraph ENTRADAS[" 1 · ENTRADAS "]
        AUD["🟦 nota de voz<br/>(.mp3)"]
        IMG["🟦 foto del componente<br/>(.png)"]
    end

    subgraph PREP[" 2 · PREPARACIÓN "]
        VAL["validaciones.py<br/>formato · tamaño · contenido<br/>8 códigos de error"]
        CACHE[("caché por hash<br/>18 468 ms → 3 ms")]
    end

    subgraph PERC[" 3 · PERCEPCIÓN "]
        STT["🟦 stt.py · whisper-1<br/>confianza desde avg_logprob<br/>y no_speech_prob"]
        VIS["🟦 vision.py · prompt vision-v2<br/>confianza ajustada por calidad"]
        DEG{{"degradación controlada:<br/>si falta una fuente, sigue<br/>y baja la confianza"}}
    end

    subgraph FUENTES[" 4 · FUENTES DE DATOS "]
        TEL["🟨 consultar_telemetria()<br/>SQLite modo ro<br/>margen MARGINAL/CLARA/GRAVE"]
        FICHA["🟩 consultar_unidad()<br/>SQLite modo ro<br/>órdenes · km · ruta · pasajeros"]
        BD[("data/flota.db<br/>9 tablas")]
    end

    subgraph MEM[" 5 · MEMORIA "]
        EXP["memoria.py<br/>expediente por unidad<br/>ventana de 24 h"]
    end

    subgraph AGENTE[" 6 · AGENTE "]
        LLM["🟧 agente.py<br/>instrucciones agente-v2<br/>salida estructurada"]
        POL["POLÍTICA DETERMINISTA<br/>politica.py · R1-R5<br/>+ 4 detectores de contradicción<br/><b>solo puede endurecer</b>"]
    end

    subgraph DEC[" 7 · DECISIÓN "]
        ACC{"LIBERAR · PROGRAMAR<br/>INMOVILIZAR · NO_DECIDIR"}
    end

    subgraph CONTROL[" 8 · CONTROL · HUMAN IN THE LOOP "]
        PAUSA["hitl.py · la ejecución TERMINA<br/>sin escribir nada"]
        JEFE(["👤 jefe de taller<br/>otro proceso, mismo run_id"])
        APROB["🟥 registrar_orden_trabajo()<br/>orden + estado, una transacción<br/>idempotente por run_id"]
        TIMEOUT["⏱ timeout 15 min<br/>→ RETENIDA_PREVENTIVA"]
    end

    subgraph SALIDAS[" 9 · SALIDAS "]
        TXT["informe en terminal<br/>con los motivos"]
        TTS["tts.py · respuesta hablada<br/>para el patio"]
    end

    OBS["📊 OBSERVABILIDAD (transversal)<br/>observabilidad.py → trazas/ejecuciones.jsonl<br/>run_id · latencia total y por etapa · tools con argumentos<br/>errores · resultado del HITL · tokens · costo<br/>metricas.py → p95 · tasas · costo"]

    AUD --> VAL --> STT
    IMG --> VAL --> VIS
    VAL -.-> CACHE
    STT --> DEG
    VIS --> DEG
    DEG --> LLM
    BD --- TEL
    BD --- FICHA
    TEL --> LLM
    FICHA --> LLM
    EXP --> LLM
    LLM -->|propone| POL
    TEL --> POL
    FICHA --> POL
    EXP --> POL
    POL --> ACC
    ACC -->|INMOVILIZAR| PAUSA
    ACC -->|LIBERAR · PROGRAMAR · NO_DECIDIR| TXT
    PAUSA --> JEFE
    JEFE -->|aprueba| APROB
    JEFE -->|rechaza| TXT
    PAUSA -.->|nadie responde| TIMEOUT
    TIMEOUT --> APROB
    APROB --> BD
    APROB --> TXT
    TXT --> TTS
    ACC --> EXP

    STT -.-> OBS
    VIS -.-> OBS
    TEL -.-> OBS
    FICHA -.-> OBS
    LLM -.-> OBS
    POL -.-> OBS
    JEFE -.-> OBS
    APROB -.-> OBS

    classDef percepcion fill:#dbeafe,stroke:#2563eb
    classDef instrumental fill:#fef3c7,stroke:#d97706
    classDef maestro fill:#dcfce7,stroke:#16a34a
    classDef inferencia fill:#ffedd5,stroke:#ea580c
    classDef accion fill:#fee2e2,stroke:#dc2626
    classDef obs fill:#f3e8ff,stroke:#9333ea

    class AUD,IMG,STT,VIS percepcion
    class TEL instrumental
    class FICHA,BD maestro
    class LLM,POL,ACC inferencia
    class APROB,TIMEOUT accion
    class OBS obs
```

## El mismo flujo en texto (para el video)

```
  [🟦 audio]  [🟦 foto]            [🟨 telemetría]      [🟩 ficha oficial]
      |           |                      |                     |
      v           v                      |                     |
   validación de formato,                |                     |
   tamaño y CONTENIDO                    |                     |
      |           |                      |                     |
      v           v                      |                     |
    STT        visión          tool consultar_       tool consultar_
  (whisper)  (vision-v2)       telemetria()          unidad()   [SQLite ro]
      |           |                      |                     |
      +-----+-----+                      |                     |
            |  degradación               |                     |
            |  controlada                |                     |
            v                            v                     v
        +-------------------------------------------------------------+
        |   🟧 AGENTE  (agente-v2)   + memoria de las últimas 24 h     |
        |   combina, explica y PROPONE una acción con su confianza     |
        +-------------------------------------------------------------+
                                   |
                                   v
        +-------------------------------------------------------------+
        |   POLÍTICA DETERMINISTA  ·  solo puede ENDURECER             |
        |   R1 orden crítica abierta   R4 servicio vencido             |
        |   R2 magnitud de la alerta   R5 reincidencia (memoria)       |
        |   R3 dos fuentes coinciden                                   |
        |   + 4 detectores de contradicción → NO_DECIDIR               |
        +-------------------------------------------------------------+
                                   |
                 LIBERAR · PROGRAMAR · NO_DECIDIR        INMOVILIZAR
                                   |                          |
                                   |                          v
                                   |              ⏸ LA EJECUCIÓN TERMINA
                                   |                 sin escribir nada
                                   |                          |
                                   |            👤 jefe de taller (otro proceso)
                                   |              /           |            \
                                   |         aprueba       rechaza      nadie responde
                                   |            |             |              |
                                   |            v             v              v
                                   |      🟥 orden +      nada en la    RETENIDA_
                                   |      INMOVILIZADA    base          PREVENTIVA
                                   |            |             |              |
                                   +------------+-------------+--------------+
                                                |
                                                v
                                   respuesta en texto + voz (TTS)

  ═══ OBSERVABILIDAD, en todas las etapas ═══════════════════════════════
  trazas/ejecuciones.jsonl · run_id · latencias · tools con argumentos ·
  errores · resultado del HITL · tokens · costo  →  metricas.py
```

## Por qué esta arquitectura y no otra

**Alternativa descartada 1 · pasarle el audio directo a un modelo multimodal.** Habría
ahorrado una etapa y conservado el tono y la urgencia de la voz. Se descartó porque sin
transcripción no se puede registrar qué entendió el sistema, no se puede medir esa etapa
por separado y no hay forma de calcular una confianza: `whisper-1` devuelve
`avg_logprob` y `no_speech_prob`, y esas dos señales son las que detectaron que el modelo
alucinaba texto a partir del ruido del taller.

**Alternativa descartada 2 · que el agente decida y el código solo valide el formato.**
Es más simple y más "agéntico", pero deja decisiones que cuestan dinero y seguridad en
manos de un proceso probabilístico que no se puede auditar. Medido: con las instrucciones
v1, el agente proponía inmovilizar en 5 de 7 casos. Hoy propone, y una política
determinista con cinco reglas calcula la decisión final dejando cada motivo por escrito.

**Alternativa descartada 3 · un `input()` pidiendo confirmación en la misma ejecución.**
Habría sido mucho más corto, pero no es una pausa real: el jefe de taller no está sentado
frente a la terminal del patio. La aprobación llega desde otro proceso, con el mismo
`run_id`, y puede tardar horas; por eso la solicitud se guarda en disco con todo lo
necesario para ejecutarla después.

## Límites del agente, explícitos

El agente **no** decide la acción final, **no** la ejecuta, **no** compara números contra
umbrales (eso llega resuelto desde la tool), **no** inventa categorías fuera del catálogo
del taller, **no** cierra órdenes de trabajo abiertas y **no** ve la base de datos: solo
lo que las tools le entregan.
