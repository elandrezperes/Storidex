# Versión posterior: trazabilidad, registro y suficiencia temporal

El experimento OFAT E1–E5 y sus conclusiones permanecen intactos. Sus artefactos,
informes, copia del código, hashes y ZIP pertenecen a la versión medida. Las
correcciones de este documento son posteriores y no se aplican retrospectivamente.

## Trazabilidad

P3 exige al menos un ID real de campo de audiencia por premisa. P4 valida que cada
ID pertenece a la premisa y que los IDs seleccionados se materializan en beats.
P5 exige citas literales únicas en el beat al que pertenece el párrafo y conserva
sus índices tras normalizar. No acepta A/B/C como identificadores de audiencia.
P6 comprueba de nuevo la cadena. Un enlace ausente o inválido se devuelve como
fallo de contrato o hallazgo para el ciclo existente; no se fabrica un reemplazo.

Los enlaces siguen siendo decisiones propuestas: su existencia no demuestra
causalidad ni veracidad. Un campo T4 puede ser referenciado, pero conserva T4.
Validar una cadena no acredita cobertura de todos los párrafos ni juicio experto
sobre el sentido de cada relación.

## Tono y registro

P5 aplica el control léxico también durante la validación y recibe la instrucción
de registro. El verificador reconoce giros de varias palabras, como «de ley»,
con límites de palabra. P6 lo comprueba independientemente del dictamen semántico.
Se normalizan los códigos de país admitidos por el catálogo, por ejemplo EC.

La frase obligatoria se excluye del contraste de estilo: no penaliza el tono
neutro y tampoco basta para acreditar marcado. Marcado requiere un giro del
catálogo en el diálogo libre. Sin catálogo local se declara la limitación y no
se inventa un dialecto. La coincidencia con el catálogo es una comprobación
editorial, no autenticación sociolingüística. Los metadatos del tono neutro
describen español neutro, en lugar de repetir automáticamente el registro local.

## Duración

Se distinguen el cumplimiento de timecodes y la consistencia del material escrito.
La discrepancia superior al 15 % sigue dando aviso. Una discrepancia mayor que el
máximo entre 35 % del plan y 8 segundos, por exceso o por defecto, impide aprobar
automáticamente el candidato y alimenta el ciclo de corrección. Antes, el material
corto podía aprobarse y el exceso se degradaba a aviso en la revisión web.

El umbral es una guarda editorial conservadora que necesita calibración, no una
ley empírica. La estimación secundaria se etiqueta como extensión tipográfica
proporcional (55 líneas equivalentes por página), no duración medida ni conteo de
hojas físicas. No se agregan silencios ni se repite texto automáticamente para
alcanzar el objetivo. La duración real requiere lectura cronometrada o animatic.

## Versionado y comprobación

Se conservan los prompts antiguos y se añaden v4/v5 de premisas, v5/v6 de escaleta,
v7/v8/v9 de guion y v5 de revisión. El esquema de respuesta de P5 se separa del artefacto
final para exigir vínculos a la generación sin confundirlos con los párrafos.
La política de reintentos y las 3–5 revisiones de Sites se mantienen.

Las pruebas de regresión reproducen listas vacías, referencias A inválidas, citas
inexistentes, beats incorrectos, tono marcado sin giros, localismos en neutro y
timecodes de 90 s con material corto. También comprueban que estos fallos no
pueden ser anulados por un ok semántico.

`tools.check_incidence_regressions` revisa copias en memoria de los cinco candidatos
históricos sin llamar modelos ni escribir en el experimento. Sus nuevos diagnósticos
se guardan en `output/correcciones-2026-12-11/regresiones_sobre_copias/`.
Esta revisión posterior no cambia sus aprobaciones originales.

`tools.validate_corrections` permite una validación real nueva, con directorio
propio y fallo conservado. No sustituye una condición experimental ni constituye
una repetición comparable del estudio. La revisión del contenido requiere un
estudio posterior separado; estas correcciones no prueban mejor calidad.

La primera validación real posterior (`validacion_real_01`, commit `3e5a25c`)
terminó sin aprobación, con vínculos y registro marcados válidos, pero 52,9 s de
extensión tipográfica para un plan de 90 s. Se conservó íntegra; coste estimado
0,183264 USD. También quedaron registrados fallos de elenco y citas durante los
reintentos existentes. La versión siguiente añade un presupuesto orientativo de
desarrollo compartido entre P5 y P6 y errores que identifican el enlace concreto.
Mantiene el mismo umbral; no convierte aquel intento fallido en uno aprobado.

La segunda validación (`validacion_real_02`, commit `872368b`) se detuvo en P4:
`Contrato p4_escaleta, campo beats.7.descripcion: '' should be non-empty`.
Quedó conservada, con coste estimado de 0,0020115 USD. El siguiente ajuste exige
`json_schema` estricto al proveedor en P3–P5, además de validar localmente las
reglas de negocio. Se registra el formato efectivo por llamada. Es una aplicación
de [Structured Outputs de OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs),
que admite los snapshots utilizados; las respuestas incompletas, rechazos y reglas
no expresables en el esquema siguen requiriendo control de la aplicación.

La tercera validación (`validacion_real_03`, commit `d727952`) produjo JSON
estructuralmente válido pero omitió trasladar `consumo.cuando` de la premisa a los
beats. Se detuvo y conservó el diagnóstico, coste estimado 0,0023103 USD.
El feedback posterior identifica los IDs exactos ausentes y los ya usados para
que la corrección pueda atenderlos sin inventar enlaces ni relajar la cobertura.

La cuarta validación (`validacion_real_04`, commit `b60346a`) se detuvo por
timecodes no contiguos, coste estimado 0,0024006 USD. En la versión posterior P4
separa su respuesta creativa de la planificación: el modelo entrega beats con
fuentes y acciones, y el código construye los timecodes con el planificador por
función ya existente. El esquema `p4_ideacion` no pide tiempos al modelo; el
artefacto P4 final conserva su contrato y registra el método de planificación.
No se cambian descripciones ni se asignan IDs automáticamente. P6 mantiene la
comprobación independiente de suficiencia: el plan calculado no acredita duración.

La quinta validación (`validacion_real_05`, commit `59f27d0`) completó los controles
de trazabilidad y registro, pero agotó cinco revisiones con 50,7 s de extensión
tipográfica para 90 s de plan, coste estimado 0,1634248 USD. Se detectó que las
correcciones repetían exactamente la misma solicitud y respuesta. La versión
siguiente entrega el historial real de hallazgos y el número de revisión al
corrector, mantiene el error específico cuando falla un contrato y aclara que
ampliar desarrollo puede requerir nuevas acciones del mismo elenco. P3 recibe
además el briefing completo para no inventar participantes desde la premisa.
La salida máxima por defecto sube a 6000 tokens para que el JSON tipado de un
guion de 90 s pueda completarse. El presupuesto acumulado no aumenta: la guarda
de gasto sigue limitando cada llamada al techo configurado.

La sexta validación (`validacion_real_06`, commit `4201fd2`) mantuvo vínculos y
registro válidos, pero terminó sin aprobación: 54,5 s de extensión tipográfica
para 90 s, coste estimado 0,1505377 USD. La versión siguiente incorpora una
restricción editorial explícita para 60–90 s: cada párrafo de acción requiere
como mínimo dos caracteres por segundo solicitado (120 para 60 s; 180 para 90 s).
El proveedor y el validador aplican la misma condición. No se añade texto por
código ni se reduce el umbral de P6. Es una decisión de diseño orientada al
desarrollo narrativo; no prueba duración o calidad y puede requerir calibración
para piezas visuales minimalistas. Se conserva el caso fallido y su diagnóstico.

La séptima validación (`validacion_real_07`, commit `fb17855`) se detuvo sin
candidato exportable tras cinco revisiones por omisiones de la frase obligatoria
y del registro marcado, coste estimado 0,2804732 USD. La versión posterior separa
la compilación de restricciones literales y la revisión focalizada de registro:
si falta el texto exacto declarado en P0, se inserta en el cierre con el elenco
autorizado y se registra como `mandatory_phrase`, nivel T1 y origen P0. No se
atribuye al modelo ni se fabrica un vínculo a la audiencia para ese literal.

Si falta registro, una llamada específica al escritor revisa un diálogo libre
sin vínculos. Las citas ya trazadas y la frase obligatoria son inmutables en esa
revisión. Se registran texto anterior, texto nuevo y procedencia editorial T4
en `compiler_changes`. Si no existe un diálogo seguro, falla antes de modificar
una cita. La salida final se vuelve a comprobar en P6 con los mismos umbrales.

La octava validación (`validacion_real_08`, commit `737b604`) obtuvo tres revisiones
automáticas consecutivas sin hallazgos: plan de 90 s, extensión tipográfica de
71,5 s, registro marcado identificado por «chuta» y dos vínculos con tres IDs
válidos de audiencia. Conserva el aviso por discrepancia superior al 15 %; no
hubo lectura cronometrada. Coste estimado 0,0380575 USD. En ese caso la frase y
el registro ya estaban presentes, por lo que `compiler_changes` quedó vacío;
la inserción literal y la revisión focalizada están comprobadas con regresiones.

La revisión visual posterior detectó que las acciones usaban el alias de audiencia
Andrés y el diálogo el actor Mateo, pese a la aprobación automática. Se añadió una
vinculación determinista explícita al protagonista, protegiendo marca, frase y
espacio fijo, y registrando cada sustitución y eventual actualización de cita.
No se cambian IDs, hechos ni la ficha. Se verifica mediante reproducción sin API
en una carpeta independiente; el candidato real 08 permanece intacto. Esto ilustra
un límite de los revisores automáticos, no una prueba de calidad creativa.
