# Preanálisis de crédito de nómina: el LLM lee, las reglas deciden

Demostración de portafolio. A partir de un recibo de nómina mexicano, el sistema extrae los datos, indica cuáles pasaron la validación y cuáles requieren revisión humana, y calcula la capacidad de descuento.

El principio que se busca demostrar es la separación de responsabilidades:

- **El LLM solo transcribe.** Convierte el texto del documento a un esquema fijo. No calcula, no interpreta y no aprueba nada.
- **Cada dato lleva su evidencia.** Un campo sin el fragmento de texto que lo respalda se envía a revisión. Nunca se inventa un valor.
- **El código decide.** La validación, la aritmética y la regla de negocio son deterministas y tienen pruebas.

## Estado

Está terminado el primer hito, que se ejecuta localmente: lectura de PDF digitales, extracción, validación, capacidad de descuento, corpus sintético y evaluación. Por ahora se usa desde la línea de comandos y solo procesa el corpus sintético; no hay una interfaz para cargar recibos.

Todavía no están construidos las preguntas sobre la política de crédito con citas (RAG), la API ni el despliegue en AWS.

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

<!-- results:end -->

### Cómo leer la tabla

- **Exactitud**: valores iguales al esperado, entre todos los valores del campo. Un valor esperado que falta cuenta como error.
- **Enviados a revisión**: valores que una regla marcó para revisión humana, sean correctos o no.
- **Erróneos no enviados a revisión**: el indicador más importante, porque son los errores que nadie revisaría.
- En los renglones de percepciones, deducciones y otros pagos, cada renglón cuenta como un valor. Por eso el número de valores no es el mismo en todos los campos.
- Los campos se miden solo en los recibos sin alterar. Esos recibos se procesan **sin su XML**, que se usa únicamente para calificar: si el sistema lo recibiera, la comparación detectaría cualquier error de lectura y ocultaría la tasa real.
- En esta ejecución, los recibos sin alterar que llegaron a revisión son los tres de nómina extraordinaria. Es el comportamiento esperado: la regla los envía a revisión aunque la lectura sea correcta.
- Los recibos alterados tienen una falsificación deliberada, por ejemplo un neto modificado o un renglón de deducción eliminado. Uno se cuenta como detectado solo si la regla prevista marcó todos los campos previstos.

### Límites de estos resultados

- **Los datos son sintéticos.** Los recibos los genera este mismo proyecto, con texto limpio y conceptos genéricos. El resultado no permite estimar la exactitud con recibos reales.
- **Los resultados solo aplican a los diseños de recibo probados**, que se indican arriba de la tabla. Un recibo real puede tener otra distribución, otras etiquetas o texto en varias columnas.
- **El texto proviene de la capa digital del PDF.** No se midieron fotografías, escaneos ni OCR.
- **Es un solo modelo y una sola ejecución.** No se midió la variación entre ejecuciones ni se comparó con otros modelos.
- **El corpus es pequeño.** Con esta cantidad de valores por campo, no observar errores no equivale a una tasa de error de cero.
- **El tiempo es el de la llamada al modelo, con la red incluida**, medido desde un solo equipo. No es el tiempo total del proceso.
- **El costo** se calcula con los tokens de las llamadas grabadas y los precios publicados del modelo, consultados el 29 de diciembre de 2026. No incluye infraestructura ni impuestos.

### Qué proveedor se midió

Las llamadas grabadas se hicieron a la **API de Anthropic** con el modelo `claude-haiku-5-5`. No se hicieron a Amazon Bedrock, que era el proveedor previsto: el 29 de diciembre de 2026, AWS rechazó la cuota de uso de Bedrock solicitada para la cuenta.

El cambio consistió en agregar otro adaptador detrás del mismo puerto. El dominio, el prompt y el esquema no cambiaron. El adaptador de Bedrock sigue en el repositorio y pasa las mismas pruebas de contrato con un cliente simulado, pero **no se ha ejecutado contra el servicio real**, así que la tabla no dice nada sobre su costo ni su tiempo de respuesta.

## Cómo reproducirlo

Se necesita [uv](https://docs.astral.sh/uv/), que instala también Python 3.12. No hacen falta credenciales ni una cuenta en la nube: la evaluación usa las respuestas reales grabadas en `data/synthetic/recordings/` y no hace ninguna llamada.

| Comando | Qué hace |
|---|---|
| `uv sync --locked` | Instala las dependencias fijadas en `uv.lock` |
| `uv run python -m eval corpus` | Genera los recibos sintéticos (PDF y XML) en `data/synthetic/corpus/` |
| `uv run python -m eval run` | Reproduce las grabaciones, calcula las métricas y actualiza la tabla de este archivo |
| `uv run python -m eval run --check` | Falla si la tabla no corresponde a las grabaciones. La integración continua lo ejecuta en cada pull request |
| `uv run pytest` | Ejecuta las pruebas y exige al menos 90% de cobertura en `app/core` |

La tabla no se edita a mano. Si falta una grabación, si está dañada o si no corresponde a una llamada pagada, el comando falla y no modifica este archivo.

## Cómo funciona

1. **Lectura**: se obtiene el texto del PDF. Si el archivo no se puede leer o no tiene texto, no se llama al LLM y el recibo pasa a revisión.
2. **Extracción**: el LLM devuelve cada valor tal como está impreso, junto con el fragmento del que proviene.
3. **Validación**: el código comprueba lo siguiente.
   - Que la evidencia exista en el documento y contenga el valor.
   - El formato del RFC y de la CURP, y el dígito verificador del RFC.
   - Que percepciones más otros pagos menos deducciones sea igual al neto, en centavos enteros y sin tolerancia.
   - Que los renglones sumen sus totales y que el periodo sea coherente.
   - Que los datos coincidan con el XML del CFDI, cuando se proporciona.
4. **Capacidad de descuento**: el 40% de la suma del neto y los préstamos que ya se descuentan, menos esos préstamos, con un mínimo de cero. Si un dato necesario está en revisión o la nómina es extraordinaria, el sistema no muestra una cantidad e indica el motivo. La política es inventada y no corresponde a ninguna institución.

La arquitectura es hexagonal. `app/core` contiene el dominio y no importa ningún framework, SDK ni servicio de nube; `app/infrastructure` contiene los adaptadores, y `eval` contiene el corpus y la evaluación.

## Por qué los validadores aceptan fechas imposibles

Los RFC y las CURP del corpus contienen fechas que no existen, como el 30 de febrero. Es intencional: ninguna persona ni empresa puede tener un identificador con esa fecha, de modo que los datos sintéticos no pertenecen a nadie. Los apellidos y las empresas también son inventados.

Esos identificadores cumplen el patrón que publica el SAT, que limita el mes y el día por separado y no comprueba que la fecha exista. Los validadores aplican ese mismo patrón y, por lo tanto, los aceptan. Un sistema en producción debería agregar la comprobación de la fecha.

## Siguientes pasos

Previstos en este proyecto:

- Preguntas sobre la política de crédito, con cita del párrafo o la respuesta "no está en la política", y su propia evaluación.
- API, lectura de escaneos con Amazon Textract y despliegue en AWS.
- Más diseños de recibo y escaneos en el corpus, con resultados separados por tipo de documento.

Fuera del alcance de la demostración:

- Ajuste fino (fine-tuning) de un modelo.
- Calificación de riesgo crediticio.
- Lectura de identificaciones oficiales.
- Portal con inicio de sesión.
