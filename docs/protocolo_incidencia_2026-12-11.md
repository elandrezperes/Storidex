# Protocolo previo: incidencia de variables

Se ejecutan cinco condiciones una sola vez, en orden E1–E5, con premisa A por ID:
base, réplica exacta, audiencia alternativa, tono neutro y duración de 90 s.
Se reutilizan el dossier y la audiencia del caso de café aprobado del 23 de noviembre.
El briefing histórico de 15 s se adapta una vez a 30 s antes de congelarlo.

La audiencia alternativa modifica tres afirmaciones T4 (problema, detonante,
anti-persona), conservando el segmento y todos los otros campos. No se inventan
entrevistas ni respaldo documental. El tono original marcado se contrasta con neutro:
es intensidad del registro regional, no una nueva categoría de humor.

Los snapshots de los modelos se comprueban contra la cuenta antes del experimento.
Se fijan versiones, prompts, entradas, parámetros, código y techo común de presupuesto.
Las semillas no se envían: se conserva el comportamiento existente. La réplica
E1/E2 estima descriptivamente la variabilidad natural observada en un único par.

Grounding: un sondeo previo separado determina disponibilidad. La cuota agotada
obliga a desactivarlo uniformemente. Se guarda el error exacto. No se mezclan
condiciones de búsqueda y no se renueva el dossier entre ejecuciones.

El ciclo de Sites se reutiliza sin rediseño (3 revisiones mínimas, 5 máximas),
incluido su reintento de contrato. Se conservan mensajes, respuestas, candidatos,
costes y errores, también cuando el candidato no obtiene aprobación interna.
Un error fatal detiene la secuencia y deja pendientes las condiciones posteriores.
El directorio de salida debe ser nuevo: nunca se sobrescribe ni relanza una ejecución.

Presupuesto configurado: 2 USD por condición, 10 USD para cinco. Límite de salida
común: 6000 tokens. Son guardas y estimaciones por tokens, no facturas. El sondeo
previo y la infraestructura se registran por separado.

Análisis prefijado: Levenshtein normalizada en tokens de diálogo, junto con citas
literales de premisas, escaleta y guion. El contraste de E3–E5 frente a E1 se compara
con E1/E2. Exceder el único par de réplica no es significación estadística ni
prueba causal concluyente. No se mide calidad, superioridad o eficacia comercial.
Los vínculos solo se acreditan si los identificadores ya existen en los artefactos;
no se crean enlaces semánticos para completar la tabla.

Comando (desde la raíz, con la clave ya autorizada en el entorno):

```sh
python -m tools.incidence --live \
  --pilot output/piloto-final-20261123/runs/usuarios/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb/e1673132832e470da13db35258c32aae \
  --preflight output/incidencia-2026-12-11-prerrequisitos/preflight.json \
  --output output/incidencia-2026-12-11 --code-commit SHA_CONGELADO
```

Un ensayo sin `--live` debe guardarse en otro directorio y queda marcado
`dry_NOT_EVIDENCE`: no cuenta entre las cinco ejecuciones reales.
