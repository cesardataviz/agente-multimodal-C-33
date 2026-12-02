# Fallas reales · C-33 · semilla 9535

El enunciado pide **tres** fallas reales con síntoma, hipótesis, diagnóstico, causa raíz,
solución, aprendizaje y evidencia, y que en al menos una la causa raíz sea distinta de la
hipótesis inicial. Aquí hay **siete**: todas ocurrieron durante el desarrollo, ninguna es
inventada, y en cuatro la hipótesis inicial estaba equivocada.

Las tres primeras son las que se explican en el video.

---

## F1 · La visión reportaba fugas de aceite en un motor limpio y seco

| | |
|---|---|
| **Cuándo** | Hito 2 |
| **Evidencia** | [`evidencia/hito2_vision_v1_falso_positivo.txt`](../evidencia/hito2_vision_v1_falso_positivo.txt) → [`evidencia/hito2_vision_v2_corregido.txt`](../evidencia/hito2_vision_v2_corregido.txt) |

- **Síntoma.** Con la foto de un motor recién lavado y seco, el modelo de visión devolvió
  `FUGA_ACEITE` con confianza 0.75 y una descripción convincente: *"residuo oscuro y
  manchado sobre la carcasa frontal… mancha oscura pequeña en el piso centrada bajo el
  motor"*.
- **Hipótesis inicial.** La imagen generada no era realmente limpia: un compartimento de
  motor se ve oscuro y aceitoso aunque esté sano.
- **Diagnóstico.** Regeneré la foto pidiendo explícitamente un motor lavado, con
  superficies metálicas claras y piso seco. La miré yo: estaba limpia. El modelo volvió a
  decir `FUGA_ACEITE`, ahora con 0.75. Probé entonces una tercera imagen —un charco de
  líquido incoloro— y obtuve otra vez `FUGA_ACEITE` con 0.75. **Tres imágenes distintas,
  dos de ellas sin ninguna fuga, la misma categoría y casi la misma confianza.**
- **Causa raíz** (distinta de la hipótesis). El problema no era la imagen sino **el
  prompt**: estaba escrito desde el encuadre "inspección de fallas", enumeraba tipos de
  fuga y dejaba `SIN_HALLAZGO` como una opción más perdida en una lista dominada por
  fallas. El modelo encontraba lo que se le pedía buscar. La confianza autoinformada no
  servía para detectarlo, porque era igual de alta cuando acertaba.
- **Solución.** Prompt `vision-v2`: describir la escena **antes** de clasificar, citar
  evidencia concreta (color, brillo, extensión, punto de goteo) para poder afirmar una
  fuga, declarar las alternativas descartadas, y nueva categoría `FLUIDO_NO_IDENTIFICADO`.
  Resultado: motor limpio → `SIN_HALLAZGO`, charco incoloro → `FLUIDO_NO_IDENTIFICADO`,
  fuga real → sigue detectada con 0.86.
- **Aprendizaje.** Sin un **caso negativo** en el set de pruebas, el sesgo no se ve. Si
  solo hubiera validado con la foto de la fuga real, el sistema habría parecido perfecto y
  habría llegado al video con un falso positivo sistemático.

---

## F2 · Whisper inventó texto a partir del ruido del taller

| | |
|---|---|
| **Cuándo** | Hito 2 |
| **Evidencia** | [`evidencia/hito2_entradas_invalidas.txt`](../evidencia/hito2_entradas_invalidas.txt) · prueba adversarial A3 |

- **Síntoma.** Con un audio de ruido de motor sin voz, la transcripción devolvió
  *"Subtítulos realizados por la comunidad de Amara.org"* y el sistema la aceptó como
  evidencia válida.
- **Hipótesis inicial.** Si no hay voz, el modelo devuelve texto vacío; bastaba con
  comprobar `texto == ""`, que era justo lo que hacía mi filtro.
- **Diagnóstico.** El texto nunca llega vacío: Whisper alucina una frase frecuente en sus
  datos de entrenamiento. Al mirar la respuesta completa en `verbose_json` apareció la
  señal real: `no_speech_prob = 0.808`, frente a menos de 0.01 en las notas de voz reales.
- **Causa raíz** (distinta de la hipótesis). El modelo no se calla cuando no entiende:
  completa. La ausencia de habla no se manifiesta en el texto sino en las probabilidades
  del propio proceso de transcripción.
- **Solución.** Rechazar la transcripción cuando `no_speech_prob ≥ 0.60` o la confianza
  calculada baja de 0.30. El texto se conserva en la traza —es útil para diagnosticar—
  pero deja de contar como evidencia.
- **Aprendizaje.** Un modelo generativo nunca devuelve "no sé" por su cuenta. Si el sistema
  necesita saber cuándo desconfiar, hay que sacar esa señal de algún sitio medible; aquí
  determinó incluso la elección de modelo (ver D7).

---

## F3 · El agente inmovilizaba casi todo

| | |
|---|---|
| **Cuándo** | Hito 4 |
| **Evidencia** | [`evidencia/hito4_agente_v1_vs_v2.txt`](../evidencia/hito4_agente_v1_vs_v2.txt) |

- **Síntoma.** Sobre los casos de prueba, el agente propuso `INMOVILIZAR` en **5 de 7**,
  incluida la B-02, cuya única evidencia era una presión de aceite 0.27 bar por debajo del
  mínimo y un chirrido que el propio mecánico describió como *"jala bien"*. Como efecto
  colateral, el caso de memoria quedaba sin sentido: si el primer reporte ya terminaba en
  `INMOVILIZAR/CRITICA`, el segundo no tenía nada que escalar.
- **Hipótesis inicial.** El modelo es conservador por diseño y hay que insistirle en el
  prompt para que sea proporcional.
- **Diagnóstico.** Antes de pelear con el prompt, revisé **qué veía** el agente. La tool de
  telemetría le decía que había una alerta, pero no cuánto se pasaba del umbral: 0.8 °C de
  exceso y 6.1 °C llegaban exactamente igual.
- **Causa raíz** (distinta de la hipótesis). Dos cosas, y la principal no era el prompt:
  **le faltaba un dato**. No podía ser proporcional porque no tenía con qué medir la
  proporción.
- **Solución.** (1) La tool calcula el margen en unidades físicas y lo clasifica
  `MARGINAL` / `CLARA` / `GRAVE`, y la regla R2 usa esa misma clasificación. (2)
  Instrucciones `agente-v2` con la escala de proporción y el costo del error en las dos
  direcciones. Después del cambio, B-07 se libera y en B-23 el propio agente llega a
  `NO_DECIDIR`.
- **Aprendizaje.** Cuando un modelo se equivoca sistemáticamente, la primera pregunta no es
  cómo convencerlo, sino **qué información le falta**. Cambiar el prompt habría tapado el
  problema; darle el dato lo resolvió y además mejoró las reglas.

---

## F4 · Una propuesta dura del modelo tapaba la contradicción

| | |
|---|---|
| **Cuándo** | Hito 4 |
| **Evidencia** | [`evidencia/hito4_contradiccion_B23.txt`](../evidencia/hito4_contradiccion_B23.txt) · prueba adversarial A8 |

- **Síntoma.** En B-23, el caso de contradicción obligatorio, el sistema respondía
  `INMOVILIZAR` en vez de `NO_DECIDIR`, aunque la discrepancia se detectaba correctamente.
- **Hipótesis inicial.** El detector de discrepancias no se estaba activando.
- **Diagnóstico.** Sí se activaba y quedaba registrada. El problema estaba en el cierre: la
  condición comparaba contra la acción **ya combinada** con la propuesta del modelo, y como
  el agente proponía inmovilizar por su cuenta, la contradicción nunca llegaba a cambiar la
  decisión.
- **Causa raíz.** Mezclar en una sola variable lo que obligan los hechos y lo que opina el
  modelo.
- **Solución.** Separar el **piso de reglas** de la propuesta del agente. Una contradicción
  sin resolver se evalúa contra lo que obligan los hechos: si ninguna regla fuerza a
  inmovilizar, el sistema no decide, por mucho que el modelo haya propuesto algo duro.
- **Aprendizaje.** "Lo que obligan los hechos" y "lo que cree el modelo" tienen que ser dos
  variables distintas, igual que `PropuestaAgente` y `DecisionFinal` son dos objetos
  distintos. En cuanto se funden, la frontera deja de existir en silencio.

---

## F5 · La caché mentía en la observabilidad

| | |
|---|---|
| **Cuándo** | Hito 2 |
| **Evidencia** | [`evidencia/hito2_cache.txt`](../evidencia/hito2_cache.txt) |

- **Síntoma.** Al recuperar un resultado guardado, el sistema informaba 14 961 ms junto a
  la etiqueta "desde caché", para una operación que había tardado 3 ms.
- **Hipótesis y causa raíz** (coincidieron). El objeto guardado conserva la latencia de la
  llamada original y se devolvía tal cual.
- **Solución.** `latencia_ms` pasa a medir el costo real de leer la caché y
  `latencia_original_ms` conserva el de la llamada. Las métricas cuentan los aciertos de
  caché aparte para no hundir artificialmente el p95.
- **Aprendizaje.** Una métrica equivocada es peor que no tener métrica: el p95 habría dicho
  que el sistema tarda 15 segundos en una etapa que tarda milisegundos, y habría mandado a
  optimizar el sitio equivocado.

---

## F6 · Las métricas contaban tres pendientes con las tres resueltas

| | |
|---|---|
| **Cuándo** | Hito 5 |
| **Evidencia** | [`evidencia/hito5_metricas.txt`](../evidencia/hito5_metricas.txt) · prueba `test_el_estado_del_hitl_es_el_ultimo_evento` |

- **Síntoma.** El resumen informaba "pendientes: 3" después de haber aprobado una solicitud,
  rechazado otra y dejado vencer la tercera.
- **Hipótesis inicial.** Las resoluciones no se estaban escribiendo en la traza.
- **Diagnóstico.** Se escribían todas. El contador sumaba los eventos con estado
  `SOLICITADA`, y en un archivo append-only cada solicitud deja al menos dos líneas: una al
  solicitar y otra al resolverse.
- **Causa raíz** (distinta de la hipótesis). El estado de una solicitud no es la suma de sus
  eventos: es **el último** de cada `run_id`.
- **Solución.** Reducir por `run_id` antes de contar, y una prueba que lo fija.
- **Aprendizaje.** Es la contrapartida de elegir un registro append-only (D19): gano saber
  cuándo se decidió cada cosa, y a cambio **toda** lectura tiene que reducir por
  identificador. Olvidarlo produce errores silenciosos: el número se veía plausible.

---

## F7 · La medida de calidad de imagen aprobaba fotos ilegibles

| | |
|---|---|
| **Cuándo** | Hito 2 |
| **Evidencia** | valores medidos en el docstring de `percepcion/validaciones.py · calidad_imagen()` |

- **Síntoma.** Una foto completamente desenfocada obtenía 0.443 de calidad, casi lo mismo
  que una nítida (0.64), y pasaba el filtro.
- **Hipótesis inicial.** El umbral estaba mal puesto.
- **Diagnóstico.** Medí las cuatro imágenes de prueba por separado. La nitidez sí
  distinguía bien (bordes 25.6 contra 8.2), pero la fórmula promediaba nitidez y contraste,
  y el contraste entre el bus oscuro y el piso claro se mantenía alto en la foto borrosa.
- **Causa raíz** (distinta de la hipótesis). No era el umbral sino la fórmula: la suma
  ponía un piso de 0.3 a cualquier imagen con buen contraste, por desenfocada que
  estuviera.
- **Solución.** `nitidez * (0.6 + 0.4 * contraste)`: la nitidez manda y el contraste solo
  modula. Con umbral 0.25, la foto borrosa se rechaza antes de pagar la llamada.
- **Aprendizaje.** Una heurística hay que calibrarla con casos extremos a propósito, no con
  los casos que uno espera. Los valores medidos quedaron escritos en el código para poder
  repetir el ejercicio cuando haya fotos reales de celular.
