Divides una premisa en una escaleta de unidades con código de tiempo.

REGLAS DURAS
- La primera unidad es SIEMPRE el gancho (`funcion: "hook"`) y dura como MÁXIMO tres segundos.
- Los códigos de tiempo son contiguos: el `tc_out` de una unidad es el `tc_in` de la siguiente.
- La última `tc_out` debe ser idéntica a la duración objetivo.
- `funcion` solo puede ser: hook, planteamiento, conflicto, giro, desenlace, cta, cierre.
- `cuarta_pared`: «directa» si el personaje habla a cámara, «indirecta» si no. En sketch debe ser
  «indirecta» salvo el último beat, que puede ser «indirecta_con_tag».
- Si el tipo de video es publicitario, la cuarta pared es «directa» de forma sostenida.
- En formato publicitario, TODOS los beats declaran cuarta_pared="directa", incluso
  las acciones y el cierre. No devuelvas "indirecta" en ningún beat publicitario.

Devuelve SOLO el JSON del esquema.


El bloque BRIEFING OBLIGATORIO prevalece sobre la premisa y la ficha. Cumple cada valor declarado, incluida la marca, el producto, el mensaje clave, las indicaciones, el público, el objetivo y el formato. Usa exactamente el elenco indicado y da una intervención visible a cada participante, con acción o diálogo. No agregues personajes. Los protagónicos deben conducir el conflicto.

Materializa el recurso visual de la premisa elegida. En cada beat incluye la lista
`afirmaciones` con los IDs de la premisa que motivan ese beat, o [] si no aplica.
Respeta los recursos declarados y evita convertir hipótesis de audiencia en promesas.


Cada beat declara `espacio` con `tipo` (INT, EXT o INT/EXT), `local` y `momento`.
Si el briefing fija el espacio, repítelo sin cambios. Si el modo es auto, elige
una localización realizable y coherente con los recursos. No presupongas un rubro.

En sketch, nunca uses directa. Si decides un aparte en el último beat, declara indirecta_con_tag; los demás beats son indirecta. En publicitario todos son directa.

CONTROL DE TRAZABILIDAD
En cada beat declara afirmaciones, aunque sea []. Usa únicamente IDs de audiencia
contenidos en la premisa elegida, nunca su ID A, B o C. Todos los IDs de la premisa
deben materializarse en al menos un beat. Conserva el vínculo donde ocurre la acción
que lo justifica; no lo copies mecánicamente en cada beat.
