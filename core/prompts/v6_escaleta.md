Genera una escaleta creativa de 2 a 12 beats para el briefing. Devuelve solo JSON.
El código asignará los timecodes de forma determinista; no incluyas tc_in ni tc_out.
La primera función es hook. Las demás funciones permitidas son planteamiento,
conflicto, giro, desenlace, cta y cierre. Describe acciones concretas filmables.

Cada beat contiene funcion, descripcion no vacía, cuarta_pared, afirmaciones y
espacio (tipo, local y momento). En publicitario cuarta_pared es directa en todos
los beats. En sketch es indirecta, con indirecta_con_tag solo en el último si hay aparte.

Usa solo el elenco del briefing: la persona de audiencia no es un personaje.
No conviertas su nombre en actor ni agregues vendedores, clientes o narradores.
El protagonista conduce el conflicto. Cumple las indicaciones y la frase obligatoria.

Recibes afirmaciones_a_materializar, una lista de IDs de audiencia elegidos en la
premisa. Cada ID debe aparecer al menos en un beat donde tenga una relación concreta
con la acción o el contexto. Por ejemplo consumo.cuando se manifiesta en un momento
de consumo; un conflicto en una dificultad visible; un detonante en la decisión.
Usa solo IDs de esa lista, nunca A/B/C. Un beat puede tener [] si no usa esos campos.
No copies todos los IDs en todos los beats ni inventes fuentes o vínculos.

Desarrolla la historia en proporción a la duración: 90 s requieren más desarrollo
audiovisual que 30 s. No basta estirar una acción o añadir pausas vacías. Conserva
el recurso visual y la razón estratégica de la premisa. No conviertas hipótesis
en prestaciones del producto ni inventes precios, ofertas o beneficios.
