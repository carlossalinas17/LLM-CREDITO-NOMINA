# Preanálisis de crédito de nómina: el LLM lee, las reglas deciden

Demostración de portafolio. A partir de un recibo de nómina mexicano, el sistema extrae los datos, indica cuáles pasaron la validación y cuáles requieren revisión humana, y calcula la capacidad de descuento. También responde preguntas sobre una política de crédito ficticia, con la cláusula que cita.

El principio que se busca demostrar es la separación de responsabilidades:

- **El LLM solo transcribe el recibo.** Convierte el texto del documento a un esquema fijo. No calcula, no interpreta y no aprueba nada.
- **Cada dato lleva su evidencia.** Un campo sin el fragmento de texto que lo respalda se envía a revisión. Nunca se inventa un valor.
- **El código decide.** La validación, la aritmética y la regla de negocio son deterministas y tienen pruebas.
- **Una respuesta sobre la política se muestra solo si sus citas existen.** El LLM la redacta a partir de las cláusulas que recibe, y el código comprueba cada cita y cada cifra antes de mostrarla.

## Estado

Están terminados los dos primeros hitos, que se ejecutan localmente:

- **Recibos**: lectura de PDF digitales, extracción, validación, capacidad de descuento, corpus sintético y evaluación.
- **Preguntas sobre la política de crédito (RAG)**: búsqueda de las cláusulas, respuesta con citas comprobadas y evaluación.

Por ahora se usa desde la línea de comandos y solo procesa el corpus sintético y un conjunto fijo de 20 preguntas. No hay una interfaz para cargar recibos ni para hacer preguntas nuevas.

El tercer hito está en desarrollo: una API y una página web en español, y su despliegue en AWS. Todavía no están construidos. La lectura de escaneos no forma parte de ese hito (consulte [Siguientes pasos](#siguientes-pasos)).

## Resultados

<!-- results:start -->

Corpus: 30 recibos sintéticos (semilla 20261222, diseño A). Modelo: `claude-haiku-5-5`. Prompt: `extraction-v1`. Fecha de grabación: 2026-12-30 (UTC).

| Campo | Valores | Exactitud | Enviados a revisión | Erróneos no enviados a revisión |
|---|---:|---:|---:|---:|
| Nombre del empleado | 24 | 100.0% | 0.0% | 0.0% |
| RFC del empleado | 24 | 100.0% | 0.0% | 0.0% |
| CURP del empleado | 24 | 100.0% | 0.0% | 0.0% |
| Nombre del empleador | 24 | 100.0% | 0.0% | 0.0% |
| Inicio del periodo | 24 | 100.0% | 0.0% | 0.0% |
| Fin del periodo | 24 | 100.0% | 0.0% | 0.0% |
| Tipo de nómina | 24 | 100.0% | 0.0% | 0.0% |
| Total de percepciones | 24 | 100.0% | 0.0% | 0.0% |
| Total de deducciones | 24 | 100.0% | 0.0% | 0.0% |
| Neto a pagar | 24 | 100.0% | 0.0% | 0.0% |
| Renglones de percepciones | 40 | 100.0% | 0.0% | 0.0% |
| Renglones de deducciones | 64 | 100.0% | 0.0% | 0.0% |
| Total de otros pagos | 12 | 100.0% | 0.0% | 0.0% |
| Renglones de otros pagos | 12 | 100.0% | 0.0% | 0.0% |

| Resultado del corpus | Valor |
|---|---|
| Recibos sin alterar enviados a revisión | 3 de 24 (12.5%) |
| Recibos alterados detectados | 6 de 6 |
| Costo por documento, según los tokens grabados | USD 0.000688 en promedio; USD 0.0206 en total (30 llamadas) |
| Tiempo de la llamada al modelo por documento, sin contar la lectura del PDF | p50 3,036 ms; p95 3,528 ms |

**Solo se evaluaron PDF digitales**: el corpus no contiene escaneos.

### Preguntas sobre la política de crédito

20 preguntas sobre una política ficticia de 20 cláusulas. Modelo: `claude-haiku-5-5`. Prompt: `policy-answer-v1`. Fecha de grabación: 2026-12-30 (UTC). Llamadas al modelo: 20. Recuperación híbrida (BM25 y embeddings locales), que envía al modelo 5 cláusulas por pregunta. Modelo de embeddings: `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q@faf4aa4225822f3bc6376869cb1164e8e3feedd0`.

| Una cláusula aceptada está entre las 5 primeras (hit@5) | Preguntas |
|---|---|
| Solo BM25 | 10 de 14 |
| Solo embeddings | 12 de 14 |
| Híbrida, la que se usa para responder | 12 de 14 |

| Resultado de las preguntas | Valor |
|---|---|
| Respuestas correctas | 11 de 14 |
| Preguntas con respuesta en la política que no se respondieron | 3 de 14 |
| Preguntas sin respuesta en la política, o que piden un cálculo, que no se respondieron, como se esperaba | 6 de 6 |
| **Respuestas incorrectas mostradas** | 0 de 20 |
| Citas válidas antes de la comprobación | 12 de 12 |
| Costo por pregunta, según los tokens grabados | USD 0.000184 en promedio; USD 0.0037 en total (20 llamadas) |
| Tiempo de la llamada al modelo por pregunta, sin contar la recuperación | p50 810 ms; p95 1,922 ms |

<!-- results:end -->

### Cómo leer los resultados de las preguntas

- **hit@5**: preguntas con respuesta en la política para las que una cláusula aceptada está entre las 5 primeras que encuentra cada método de búsqueda.
- **Respuestas correctas**: se mostraron, contienen todos los datos requeridos y citan al menos una cláusula aceptada. Lo decide el código, sin otro LLM como juez.
- **Respuestas incorrectas mostradas**: el indicador más importante. Son las que llegarían al analista sin un dato requerido, sin citar una cláusula aceptada o cuando no se esperaba ninguna respuesta.
- **Citas válidas antes de la comprobación**: se miden en lo que devolvió el modelo. Después de la comprobación siempre serían todas, porque una respuesta con una cita inválida no se muestra.
- En esta ejecución quedaron sin responder 3 preguntas que la política sí responde. En dos de ellas, la búsqueda no encontró la cláusula. En la otra, la cláusula se envió, pero el modelo indicó que no encontraba la respuesta.

### Cómo se buscan las cláusulas

Las respuestas usan **recuperación híbrida (BM25 y embeddings locales)**. BM25 ordena las cláusulas por las palabras que comparten con la pregunta. El modelo local `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q@faf4aa4225822f3bc6376869cb1164e8e3feedd0` las ordena por la cercanía de su significado. Las dos listas se combinan por posición (reciprocal rank fusion) y se envían al LLM las 5 primeras cláusulas.

- **El método cambió por un resultado.** BM25 solo se midió primero y encontró **10 de 14**. Por ese resultado, obtenido con las mismas preguntas que se publican, se agregaron los embeddings.
- **La combinación se fijó antes de medirla**: una constante de 60, peso igual y solo las 5 primeras posiciones de cada lista.
- **Hubo una corrección del diseño antes de medir los embeddings o la combinación.** La primera versión combinaba las listas completas. BM25 solo ordena las cláusulas que comparten alguna palabra con la pregunta, así que una cláusula sin palabras en común nunca se habría enviado cuando BM25 ordenara cinco o más. El autor del proyecto decidió usar solo las 5 primeras de cada lista a partir de ese cálculo, no de un resultado.
- **No se ajustó nada después de ninguna de las dos mediciones**, ni la de BM25 solo ni la del método híbrido.
- **Los vectores están en el repositorio** y la evaluación no ejecuta el modelo de embeddings. Las 20 preguntas llegan al LLM, porque la búsqueda siempre devuelve cláusulas. Por eso, que una pregunta sin respuesta quede sin responder depende de que el LLM lo indique y de las comprobaciones posteriores.
- **Una política de este tamaño cabría completa en el prompt.** La búsqueda está aquí para demostrar el método.

### Límites de los resultados de las preguntas

- **La política es ficticia**, y el mismo autor escribió la política, las preguntas y el prompt.
- **Una cita real puede no respaldar su respuesta.** El código comprueba que la cita exista en la cláusula, no que la respuesta se deduzca de ella. La evaluación solo lo detecta por los datos requeridos y las cláusulas aceptadas: una afirmación falsa junto a los datos correctos no se detecta.
- **La comprobación de cifras no considera las unidades**: solo exige que el número esté en una cita. Los números escritos con palabras no se comprueban.
- **Son 20 preguntas, un solo modelo y una corrida publicada**, de 20 llamadas pagadas. No se midió la variación entre corridas.
- Antes se hicieron **8 llamadas de prueba**, en dos corridas y con preguntas que no están entre las 20. La segunda corrida probó otra versión del prompt, que se descartó. El número incluye todas las llamadas de este hito que no produjeron una respuesta publicada.
- El costo y el tiempo se calculan igual que en los recibos, con las llamadas grabadas.

### Cómo leer los resultados de los recibos

- **Exactitud**: valores iguales al esperado, entre todos los valores del campo. Un valor esperado que falta cuenta como error.
- **Enviados a revisión**: valores que una regla marcó para revisión humana, sean correctos o no.
- **Erróneos no enviados a revisión**: el indicador más importante, porque son los errores que nadie revisaría.
- En los renglones de percepciones, deducciones y otros pagos, cada renglón cuenta como un valor. Por eso el número de valores no es el mismo en todos los campos.
- Los campos se miden solo en los recibos sin alterar. Esos recibos se procesan **sin su XML**, que se usa únicamente para calificar: si el sistema lo recibiera, la comparación detectaría cualquier error de lectura y ocultaría la tasa real.
- En esta ejecución, los recibos sin alterar que llegaron a revisión son los tres de nómina extraordinaria. Es el comportamiento esperado: la regla los envía a revisión aunque la lectura sea correcta.
- Los recibos alterados tienen una falsificación deliberada, por ejemplo un neto modificado o un renglón de deducción eliminado. Uno se cuenta como detectado solo si la regla prevista marcó todos los campos previstos.

### Límites de los resultados de los recibos

- **Los datos son sintéticos.** Los recibos los genera este mismo proyecto, con texto limpio y conceptos genéricos. El resultado no permite estimar la exactitud con recibos reales.
- **Los resultados solo aplican a los diseños de recibo probados**, que se indican arriba de las tablas. Un recibo real puede tener otra distribución, otras etiquetas o texto en varias columnas.
- **El texto proviene de la capa digital del PDF.** No se midieron fotografías, escaneos ni OCR.
- **Es un solo modelo y una sola ejecución.** No se midió la variación entre ejecuciones ni se comparó con otros modelos.
- **El corpus es pequeño.** Con esta cantidad de valores por campo, no observar errores no equivale a una tasa de error de cero.
- **El tiempo es el de la llamada al modelo, con la red incluida**, medido desde un solo equipo. No es el tiempo total del proceso.
- **El costo** se calcula con los tokens de las llamadas grabadas y los precios publicados del modelo, consultados el 29 de diciembre de 2026. No incluye infraestructura ni impuestos.

### Qué proveedor se midió

Las llamadas grabadas se hicieron a la **API de Anthropic** con el modelo `claude-haiku-5-5`. No se hicieron a Amazon Bedrock, que era el proveedor previsto: el 29 de diciembre de 2026, AWS rechazó la cuota de uso de Bedrock solicitada para la cuenta.

El cambio consistió en agregar otro adaptador detrás del mismo puerto. El dominio, el prompt y el esquema no cambiaron. El adaptador de Bedrock sigue en el repositorio y pasa las mismas pruebas de contrato con un cliente simulado, pero **no se ha ejecutado contra el servicio real**, así que las tablas no dicen nada sobre su costo ni su tiempo de respuesta. Las preguntas sobre la política solo tienen adaptador para la API de Anthropic.

## Cómo reproducirlo

Se necesita [uv](https://docs.astral.sh/uv/), que instala también Python 3.12. No hacen falta credenciales, una cuenta en la nube ni el modelo de embeddings: la evaluación usa las respuestas reales grabadas en `data/synthetic/recordings/` y los vectores de `data/synthetic/policy/`, y no hace ninguna llamada.

| Comando | Qué hace |
|---|---|
| `uv sync --locked` | Instala las dependencias fijadas en `uv.lock` |
| `uv run python -m eval corpus` | Genera los recibos sintéticos (PDF y XML) en `data/synthetic/corpus/` |
| `uv run python -m eval run` | Reproduce las grabaciones de los recibos y de las preguntas, calcula las métricas y actualiza las tablas de este archivo |
| `uv run python -m eval run --check` | Falla si las tablas no corresponden a las grabaciones o si un vector no corresponde a su texto. La integración continua lo ejecuta en cada pull request |
| `uv run pytest` | Ejecuta las pruebas y exige al menos 90% de cobertura en `app/core` |

Las tablas no se editan a mano. Si una grabación o un vector falta, está dañado o ya no corresponde a su texto, o si una grabación no corresponde a una llamada pagada, el comando falla y no modifica este archivo.

Los vectores solo se calculan de nuevo cuando cambian la política, las preguntas o el modelo de embeddings, con `uv run --isolated --locked --group embed python -m eval embed`. Es gratuito y descarga el modelo la primera vez. Si con los vectores nuevos cambian las cláusulas que se envían, hacen falta nuevas llamadas pagadas para publicar resultados.

## Cómo funciona

El análisis de un recibo tiene cuatro pasos:

1. **Lectura**: se obtiene el texto del PDF. Si el archivo no se puede leer o no tiene texto, no se llama al LLM y el recibo pasa a revisión.
2. **Extracción**: el LLM devuelve cada valor tal como está impreso, junto con el fragmento del que proviene.
3. **Validación**: el código comprueba lo siguiente.
   - Que la evidencia exista en el documento y contenga el valor.
   - El formato del RFC y de la CURP, y el dígito verificador del RFC.
   - Que percepciones más otros pagos menos deducciones sea igual al neto, en centavos enteros y sin tolerancia.
   - Que los renglones sumen sus totales y que el periodo sea coherente.
   - Que los datos coincidan con el XML del CFDI, cuando se proporciona.
4. **Capacidad de descuento**: el 40% de la suma del neto y los préstamos que ya se descuentan, menos esos préstamos, con un mínimo de cero. Si un dato necesario está en revisión o la nómina es extraordinaria, el sistema no muestra una cantidad e indica el motivo. La política es inventada y no corresponde a ninguna institución.

Una pregunta sobre la política tiene tres:

1. **Búsqueda**: se eligen las 5 cláusulas más cercanas a la pregunta.
2. **Redacción**: el LLM recibe solo la pregunta y esas cláusulas. Devuelve una respuesta con citas literales, o indica que no la encuentra. No debe calcular ni decidir sobre un crédito.
3. **Comprobación**: el código verifica que cada cita exista en la cláusula citada y que cada cifra de la respuesta esté en una cita. El resultado es uno de tres:
   - la respuesta, con las cláusulas que cita;
   - "No se encontró la respuesta en la política.";
   - "No se pudo respaldar una respuesta con el texto de la política. Consulte el documento.", cuando una comprobación falla. La respuesta rechazada no se muestra.

La arquitectura es hexagonal. `app/core` contiene el dominio y no importa ningún framework, SDK ni servicio de nube; `app/infrastructure` contiene los adaptadores, y `eval` contiene el corpus y la evaluación.

## Por qué los validadores aceptan fechas imposibles

Los RFC y las CURP del corpus contienen fechas que no existen, como el 30 de febrero. Es intencional: ninguna persona ni empresa puede tener un identificador con esa fecha, de modo que los datos sintéticos no pertenecen a nadie. Los apellidos y las empresas también son inventados.

Esos identificadores cumplen el patrón que publica el SAT, que limita el mes y el día por separado y no comprueba que la fecha exista. Los validadores aplican ese mismo patrón y, por lo tanto, los aceptan. Un sistema en producción debería agregar la comprobación de la fecha.

## Siguientes pasos

En desarrollo, para el tercer hito:

- API y página web en español, y su despliegue en AWS. La versión pública mostrará los recibos de ejemplo y las preguntas publicadas, con las respuestas grabadas del modelo. Un recibo propio, en PDF, solo se podrá cargar al ejecutarla localmente.

Previstos después de ese hito:

- Lectura de escaneos con Amazon Textract, detrás del mismo puerto que usa el lector de PDF.
- Más diseños de recibo y escaneos en el corpus, con resultados separados por tipo de documento.
- Archivos cifrados en Amazon S3 y registro de auditoría en DynamoDB. Hoy el registro de auditoría se mantiene en memoria.

Fuera del alcance de la demostración:

- Ajuste fino (fine-tuning) de un modelo.
- Calificación de riesgo crediticio.
- Lectura de identificaciones oficiales.
- Portal con inicio de sesión.
