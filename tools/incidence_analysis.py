"""Comparación descriptiva de artefactos; no juzga calidad ni eficacia."""
from difflib import SequenceMatcher
import csv
import itertools
import json
from pathlib import Path
import re

from tools.incidence import CHANGED_CLAIMS, LEVELS, read, write

COLUMNS = ["ejecucion", "variable", "nivel_base", "nivel_alterno", "fase_afectada",
           "cambio_observado", "fragmento_base", "fragmento_alterno", "trazable_si_no",
           "coste_usd", "aprobado_interno_si_no"]


def words(text):
    return re.findall(r"\w+|[^\w\s]", text.casefold())


def distance(left, right):
    """Levenshtein normalizada en tokens; idénticos = 0, sin coincidencias = 1."""
    a, b = words(left), words(right)
    previous = list(range(len(b) + 1))
    for i, token in enumerate(a, 1):
        current = [i]
        for j, other in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (token != other)))
        previous = current
    return previous[-1] / max(len(a), len(b), 1)


def dialogue(script):
    return "\n".join(p["texto"] for p in script.get("parrafos", []) if p["tipo"] == "dialogue")


def linked(person, premise, outline, script, phase, index, quote):
    """Solo acepta el vínculo ya guardado; nunca lo fabrica desde semejanza verbal."""
    valid = set(person.get("afirmaciones", {})) & set(CHANGED_CLAIMS)
    if phase == "P3":
        return bool(valid & set(premise.get("afirmaciones", [])))
    if phase == "P4":
        return bool(valid & set(outline["beats"][index].get("afirmaciones", [])))
    for link in script.get("trazabilidad", {}).get("vinculos", []):
        beat = next((b for b in outline["beats"] if b["tc_in"] == link.get("beat")), None)
        refs = set(link.get("afirmaciones", [])) & valid
        if (link.get("parrafo") == index and link.get("fragmento", "")
                and link["fragmento"] in quote and beat
                and refs & set(beat.get("afirmaciones", []))
                and refs & set(script["trazabilidad"].get("afirmaciones", []))):
            return True
    return False


def comparison(output, execution):
    base, other = output / "E1", output / execution
    manifest = read(other / "manifest.json")
    variable, base_level, alternate_level = LEVELS[execution]
    common = dict(ejecucion=execution, variable=variable, nivel_base=base_level,
                  nivel_alterno=alternate_level, coste_usd=manifest["estimated_cost_usd"],
                  aprobado_interno_si_no=("si" if manifest["approved_internal"] else "no"))
    rows = []
    if not (base / "p5_guion.json").exists() or not (other / "p5_guion.json").exists():
        return [{**common, "fase_afectada": "detención", "cambio_observado": "no evaluable: falta artefacto",
                 "fragmento_base": "", "fragmento_alterno": "", "trazable_si_no": "no"}]
    person = read(other / "p2_audiencia.json")
    premises = read(other / "p3_premisas.json")["premisas"]
    outline = read(other / "p4_escaleta.json")
    script = read(other / "p5_guion.json")

    def add(phase, field, before, after, index=0, premise=None):
        if before == after:
            return
        traced = execution == "E3" and linked(person, premise or premises[0], outline,
                                               script, phase, index, after)
        rows.append({**common, "fase_afectada": phase,
                     "cambio_observado": f"Cambia {field}",
                     "fragmento_base": before, "fragmento_alterno": after,
                     "trazable_si_no": "si" if traced else "no"})

    base_premises = read(base / "p3_premisas.json")["premisas"]
    fields = ("caracter", "conflicto", "desenlace", "proposicion", "recurso_visual", "razon_estrategica")
    for index, premise in enumerate(premises):
        previous = next(p for p in base_premises if p["id"] == premise["id"])
        for field in fields:
            add("P3", f"premisa {premise['id']}.{field}", previous[field], premise[field],
                index=index, premise=premise)
    base_beats = read(base / "p4_escaleta.json")["beats"]
    for index, (previous, beat) in enumerate(itertools.zip_longest(base_beats, outline["beats"], fillvalue={})):
        for field in ("descripcion", "tc_in", "tc_out"):
            add("P4", f"beat[{index}].{field}", previous.get(field, ""), beat.get(field, ""),
                index=min(index, len(outline["beats"]) - 1))
    previous = read(base / "p5_guion.json")["parrafos"]
    paragraphs = script["parrafos"]
    sequence = SequenceMatcher(None, [(p["tipo"], p["texto"]) for p in previous],
                               [(p["tipo"], p["texto"]) for p in paragraphs], autojunk=False)
    for operation, a0, a1, b0, b1 in sequence.get_opcodes():
        if operation == "equal":
            continue
        for offset, (a, b) in enumerate(itertools.zip_longest(previous[a0:a1], paragraphs[b0:b1], fillvalue={})):
            add("P5", f"parrafos E1[{a0 + offset}] / {execution}[{b0 + offset}] ({operation})",
                a.get("texto", ""), b.get("texto", ""), index=b0 + offset)
    if not rows:
        rows.append({**common, "fase_afectada": "P3–P5", "cambio_observado": "sin cambio",
                     "fragmento_base": "", "fragmento_alterno": "", "trazable_si_no": "no"})
    return rows


def metric(output, execution):
    directory = output / execution
    script = read(directory / "p5_guion.json")
    if script is None:
        return None
    base = read(output / "E1" / "p5_guion.json")
    if base is None:
        return None
    outline = read(directory / "p4_escaleta.json")
    qa = read(directory / "p6_verificacion.json")
    return {"dialogue_edit_distance": round(distance(dialogue(base), dialogue(script)), 6),
            "dialogue_word_count": len(re.findall(r"\w+", dialogue(script))),
            "paragraphs": len(script["parrafos"]), "beats": len(outline["beats"]),
            "duration_estimates": qa.get("duracion")}


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def report(output):
    output = Path(output)
    manifests = {key: read(output / key / "manifest.json") for key in LEVELS}
    rows = []
    for execution in LEVELS:
        if manifests[execution]["status"] != "planned":
            rows.extend(comparison(output, execution))
    with (output / "incidencia.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    table = "| " + " | ".join(COLUMNS) + " |\n| " + " | ".join("---" for _ in COLUMNS) + " |\n"
    table += "\n".join("| " + " | ".join(cell(row[key]) for key in COLUMNS) + " |" for row in rows)
    (output / "incidencia.md").write_text(
        "# Tabla de incidencia\n\nComparaciones con E1. Citas literales de los campos; "
        "coste repetido por fila, NO sumar esta columna. Tono y duración carecen de vínculos "
        "por afirmación: un metadato no se acredita como vínculo semántico. "
        "Los enlaces guardados son propuestas del sistema, no pruebas de causalidad.\n\n" + table + "\n")
    metrics = {key: metric(output, key) for key in LEVELS}
    write(output / "metricas.json", metrics)
    completed = [key for key in LEVELS if manifests[key]["status"] == "complete"]
    stopped = [key for key in LEVELS if manifests[key]["status"] == "stopped"]
    total = sum(item["estimated_cost_usd"] for item in manifests.values())
    protocol = read(output / "protocolo_congelado.json")
    index = ["# Índice del experimento", "", f"Código: `{protocol['code_commit']}`. "
             f"Duración: `{protocol['duration_commit']}`.", "",
             "| Ejecución | Factor / nivel | Estado | Aprobación interna | Coste estimado USD |",
             "| --- | --- | --- | --- | --- |"]
    for key, item in manifests.items():
        index.append(f"| [{key}]({key}/manifest.json) | {item['variable']}: {item['alternate_level']} "
                     f"| {item['status']} | {item['approved_internal']} | {item['estimated_cost_usd']:.8f} |")
    index += ["", "[Informe](informe_incidencia.md) · [Tabla](incidencia.md) · [CSV](incidencia.csv)",
              "", "`complete` indica que el ciclo terminó, incluso con P6 no aprobado. "
              "`planned` significa no ejecutado. Nunca se reemplaza un fallo."]
    (output / "INDICE.md").write_text("\n".join(index) + "\n")
    baseline = metrics["E2"]["dialogue_edit_distance"] if metrics["E2"] else None
    text = ["# Incidencia de variables del MIIA sobre un artefacto audiovisual", "",
            "## 1. Diseño y controles", "",
            "Prueba exploratoria OFAT en el caso de producto Café Tomebamba del piloto del 23 de noviembre. "
            "Se programaron cinco ejecuciones: base, réplica idéntica, audiencia alternativa, tono alternativo y duración alternativa. "
            f"Ciclos completados: {len(completed)}/5. Modo: {protocol['mode']}.", "",
            "La adaptación común del briefing histórico fue 15 → 30 s. Por tanto, E1 es la base "
            "normalizada de este experimento y no una reproducción literal de aquel guion. "
            "Se congelaron briefing, dossier, research y persona, con hashes canónicos SHA-256 y hashes de archivos. "
            "P0 se valida en cada condición. P1 y P2 se reutilizan como entradas controladas; "
            "regenerarlos introduciría variación adicional. Se ejecutan P3, P4, P5 y P6 sin cambiar su lógica.", "",
            "V1 modifica únicamente problema, detonante y anti-persona, junto con las copias de esas afirmaciones. "
            "Mantiene segmento, perfil, consumo y lenguaje. Ambas fichas tienen cobertura 0/12 y nivel T4: "
            "son hipótesis operativas y no datos verificados. V2 cambia marcado → neutro. Este eje controla "
            "intensidad del registro regional; no demuestra un contraste humorístico → sobrio. "
            "V3 cambia 30 → 90 s; las restricciones duplicadas reflejan el mismo parámetro, no otro factor.", "",
            "La premisa se selecciona siempre por ID A, antes de ver resultados. No se reutiliza su contenido: "
            "las tres premisas se generan de nuevo. La selección humana y la agencia del usuario quedan fuera de esta condición.", "",
            f"Modelos fijados: `{protocol['models']['intermediate']}` y `{protocol['models']['writing']}`. "
            "Se registran además modelo devuelto, fingerprint, parámetros y mensajes de cada llamada. "
            f"Temperaturas: `{json.dumps(protocol['temperatures'])}`. Sin semilla enviada; límite común: 6000 tokens de salida. "
            "El protocolo conserva el reintento de contrato y el ciclo interno existentes (mínimo tres revisiones, máximo cinco), "
            "con todas las llamadas y candidatos. Esto no es un relanzamiento de una ejecución.", "",
            "El sondeo previo de Gemini figura en `protocolo_congelado.json`. Grounding desactivado uniformemente; "
            "se reutiliza el dossier histórico sin búsquedas nuevas. Las referencias creativas no constituyen "
            "evidencia observada sobre consumidores. Código y prompts se identifican por commit y hash de contenido.", "",
            "## 2. Réplica E1 frente a E2: variabilidad natural observada", ""]
    if baseline is None:
        text += ["No evaluable: la réplica no produjo artefactos suficientes. No existe línea base para atribuir incidencia."]
    else:
        text += [f"Con entradas idénticas, la distancia de edición normalizada del diálogo fue **{baseline:.6f}** "
                 "(0 = idéntico; 1 = sin tokens coincidentes). Se calcula Levenshtein en palabras y signos, "
                 "en minúsculas. Es una descripción textual de este único par, no una distribución de aleatoriedad.", "",
                 f"E1: {metrics['E1']['dialogue_word_count']} palabras de diálogo, {metrics['E1']['paragraphs']} párrafos. "
                 f"E2: {metrics['E2']['dialogue_word_count']} palabras, {metrics['E2']['paragraphs']} párrafos."]
        for row in [r for r in rows if r["ejecucion"] == "E2" and r["fase_afectada"] == "P5"
                    and r["fragmento_base"] and r["fragmento_alterno"]][:2]:
            text += ["", f"> E1: {row['fragmento_base']}", "", f"> E2: {row['fragmento_alterno']}"]
    text += ["", "## 3. Resultados por variable", ""]
    for execution in ("E3", "E4", "E5"):
        item, observed = manifests[execution], metrics[execution]
        text += [f"### {execution}: {item['variable']}", ""]
        if observed is None:
            text += [f"No evaluable. Estado: {item['status']}. No se atribuye un efecto sin artefacto.", ""]
            continue
        value = observed["dialogue_edit_distance"]
        relation = ("mayor" if value > baseline else "menor" if value < baseline else "igual") if baseline is not None else "no comparable"
        text += [f"Distancia respecto de E1: **{value:.6f}**, {relation} que la réplica ({baseline}). "
                 "Este contraste indica magnitud textual observada; no basta para separar causalmente "
                 "el efecto de la variable de la aleatoriedad con una única réplica. "
                 f"Aprobación interna: {'sí' if item['approved_internal'] else 'no'}. "
                 "El dictamen automático no equivale a calidad evaluada por personas.", ""]
        selected = [r for r in rows if r["ejecucion"] == execution]
        for phase in ("P3", "P4", "P5"):
            candidates = [r for r in selected if r["fase_afectada"] == phase
                          and r["fragmento_base"] and r["fragmento_alterno"]]
            if candidates:
                row = next((r for r in candidates if r["trazable_si_no"] == "si"), candidates[0])
                text += [f"{row['cambio_observado']} ({phase}; vínculo existente: {row['trazable_si_no']}).", "",
                         f"> E1: {row['fragmento_base']}", "", f"> {execution}: {row['fragmento_alterno']}", ""]
        if execution == "E5":
            text += ["La extensión de los timecodes y del objetivo de duración es una incidencia parametrizada "
                     "directamente verificable; no demuestra que la lectura o el montaje duren 90 segundos. "
                     f"Estimaciones de P6: `{json.dumps(observed['duration_estimates'], ensure_ascii=False)}`.", ""]
    text += ["## 4. Sensibilidad y trazabilidad", "",
             "La tabla registra todos los cambios de los seis campos creativos de P3, de las descripciones "
             "y tiempos de P4, y de los párrafos de P5. Una fila «sin cambio» conserva vacíos los fragmentos. "
             "Cambiar de texto no acredita por sí solo sensibilidad semántica a la variable. "
             "Se exige interpretar las citas junto con el contraste E1/E2 y con los identificadores retenidos.", "",
             "«Trazable: sí» en V1 exige identificadores existentes de las afirmaciones manipuladas. En P5, "
             "también exige beat existente, índice de párrafo y fragmento literal conservados por el sistema. "
             "Son vínculos propuestos, no validación humana de causalidad. Tono y duración se controlan por "
             "entradas y metadatos, pero no se inventan enlaces semánticos por afirmación para completar la tabla. "
             "Las tablas y métricas permiten registrar insensibilidad donde corresponda, sin sustituir resultados.", "",
             "## 5. Limitaciones", "",
             "Un solo caso y una sola réplica de control; no permiten estimar una distribución ni realizar "
             "inferencia estadística del efecto. No hubo evaluación humana, participantes ni jueces. "
             "Audiencia hipotética con 0/12 campos documentados, grounding inactivo y dossier histórico. "
             "Se estudia la intervención sobre artefactos intermedios, no la síntesis original de la audiencia. "
             "La corrección adaptativa interna puede cambiar el número de llamadas y el resultado final; "
             "se conserva como parte del comportamiento existente y no se iguala retrospectivamente. "
             "Las duraciones son estimaciones. Las tarifas son las referencias del código, no una factura actualizada.", "",
             "## 6. Qué permite afirmar y qué no", "",
             "Permite describir qué entradas cambiaron, qué fragmentos variaron y qué vínculos conservó el MIIA "
             "en esta condición controlada. La duración proporciona además un contraste directo del parámetro "
             "temporal. La variación textual que exceda este único par de réplica sigue siendo exploratoria. "
             "No demuestra superioridad, mejor calidad, eficacia comercial, preferencia ni representatividad poblacional.", "",
             "## 7. Coste estimado y desenlaces", "",
             f"Coste total estimado de E1–E5 efectivamente ejecutadas: **{total:.8f} USD**. "
             f"Techo: {protocol['budget_per_execution_usd']:.2f} USD por ejecución; "
             f"{protocol['maximum_five_executions_usd']:.2f} USD para las cinco. "
             "Se suman los manifiestos, no las filas del CSV. El sondeo de grounding se registra fuera de E1–E5.", ""]
    for execution, item in manifests.items():
        text.append(f"- {execution}: {item['status']}; aprobación interna={item['approved_internal']}; "
                    f"coste={item['estimated_cost_usd']:.8f} USD; tokens={item.get('tokens', {})}.")
    for execution in stopped:
        error = manifests[execution]["error"]
        text += ["", f"Detención exacta en **{execution}**: `{error['type']}: {error['message']}`. "
                 "Se conservaron los artefactos disponibles y no se ejecutaron las condiciones posteriores."]
    text += ["", "Código: " + protocol["code_commit"], "", "Detalle literal completo: [CSV](incidencia.csv), "
             "[tabla](incidencia.md), [métricas](metricas.json), [índice](INDICE.md)."]
    (output / "informe_incidencia.md").write_text("\n".join(text) + "\n")
