"""P5 · Guion en párrafos tipados. No texto libre.

Los modelos devuelven los párrafos con nombres de tipo en inglés, en mayúsculas o
con acentos («Scene Heading», «Diálogo»). Aquí se normalizan contra la lista
cerrada de tipos permitidos. Si un párrafo no encaja en ninguno, se descarta en
lugar de romper la generación.
"""
from __future__ import annotations

import json
import re

from .. import contracts, evidence, llm, referencias
from ..levels import peor
from ..normaliza import normalizar_tipo, tomar_campo, tomar_lista


def _bind_audience_actor(brief, persona, script):
    """Normaliza el alias sintético en acciones; no cambia marca ni texto literal T1."""
    name = persona.get("perfil", {}).get("nombre", "").strip()
    if not name:
        return []
    cast = brief["forma"]["participantes"]
    actor = next((p for p in cast if p.get("protagonico")), cast[0])["nombre"]
    declared = {p["nombre"].casefold() for p in cast}
    aliases = {alias for alias in (name, name.split()[0]) if alias.casefold() not in declared}
    if not aliases:
        return []
    protected = [brief["marca"]["nombre"], brief["forma"].get("especificaciones", "")]
    if brief.get("espacio", {}).get("modo") == "fijo":
        protected.append(brief["espacio"].get("local", ""))
    protected = [text for text in protected if text]
    patterns = [re.escape(text) for text in sorted(protected, key=len, reverse=True)]
    patterns.append(r"(?<!\w)(?:" + "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True)) + r")(?!\w)")
    pattern = re.compile("|".join(patterns), re.I)
    immutable = {text.casefold() for text in protected}
    def replace(text):
        return pattern.sub(lambda match: match.group() if match.group().casefold() in immutable else actor, text)
    changes, action_pairs = [], []
    for index, paragraph in enumerate(script["parrafos"]):
        if paragraph["tipo"] not in {"action", "scene_heading"}:
            continue
        if paragraph["tipo"] == "scene_heading" and brief.get("espacio", {}).get("modo") == "fijo":
            continue
        original = paragraph["texto"]
        updated = replace(original)
        if updated != original:
            paragraph["texto"] = updated
            changes.append({"path": f"parrafos[{index}].texto", "before": original, "after": updated})
            if paragraph["tipo"] == "action":
                action_pairs.append(original)
        setting = paragraph.get("espacio")
        if isinstance(setting, dict) and isinstance(setting.get("local"), str):
            original = setting["local"]
            updated = replace(original)
            if updated != original:
                setting["local"] = updated
                changes.append({"path": f"parrafos[{index}].espacio.local", "before": original, "after": updated})
    for index, link in enumerate(script.get("vinculos", [])):
        fragment = link.get("fragmento", "")
        if fragment and any(fragment in original for original in action_pairs):
            updated = replace(fragment)
            if updated != fragment:
                link["fragmento"] = updated
                changes.append({"path": f"vinculos[{index}].fragmento", "before": fragment, "after": updated})
    return ([{"kind": "audience_actor_binding", "origin": "P0.forma.participantes",
              "audience_alias": name, "actor": actor, "level": "T1", "changes": changes}]
            if changes else [])


def _compile_literal(brief, script, outline):
    """Compila exclusivamente texto literal T1 del brief, con procedencia explícita."""
    phrase = (brief["forma"].get("especificaciones") or "").strip('«»" ')
    if not phrase or any(phrase in p["texto"] for p in script["parrafos"] if p["tipo"] == "dialogue"):
        return []
    from .. import espacio
    last = outline["beats"][-1]
    setting = last.get("espacio") or espacio.construir("INT", "ESPACIO", "DÍA")
    actor = next((p for p in brief["forma"]["participantes"] if p.get("protagonico")),
                 brief["forma"]["participantes"][0])["nombre"].upper()
    block = [{"tipo": "scene_heading", "tc": last["tc_in"], "espacio": setting,
              "texto": "CIERRE — " + espacio.encabezado(setting)},
             {"tipo": "character", "texto": actor}]
    headings = [p for p in script["parrafos"] if p["tipo"] == "scene_heading"]
    if headings and headings[-1].get("tc") == last["tc_in"]:
        block = block[1:]
    if brief["forma"]["tipo"] == "publicitario":
        block.append({"tipo": "parenthetical", "texto": "(a cámara)"})
    block.append({"tipo": "dialogue", "texto": phrase})
    position = len(script["parrafos"])
    if position and script["parrafos"][-1]["tipo"] == "transition":
        position -= 1
    script["parrafos"][position:position] = block
    return [{"kind": "mandatory_phrase", "origin": "P0.forma.especificaciones",
             "level": "T1", "text": phrase}]


def _revise_register(brief, script):
    """Revisión de un diálogo sin vínculos: no reescribe citas ya trazadas."""
    from .. import registro
    check = registro.verificar_guion(brief, script)
    if check["ok"]:
        return []
    phrase = (brief["forma"].get("especificaciones") or "").strip('«»" ')
    linked = [link.get("fragmento", "") for link in script.get("vinculos", [])]
    candidates = [(i, p) for i, p in enumerate(script["parrafos"]) if p["tipo"] == "dialogue"
                  and not (phrase and phrase in p["texto"])
                  and not any(fragment and fragment in p["texto"] for fragment in linked)]
    contracts._exigir(bool(candidates), "El registro requiere revisión sin alterar citas trazadas; regenera el guion.")
    location = brief.get("ubicacion", {})
    reg = registro.obtener(location.get("pais", ""), location.get("provincia", ""), location.get("ciudad", ""))
    index, paragraph = next(((i, p) for i, p in candidates
                             if not registro.verificar(p["texto"], reg, brief["forma"]["tono"])["ok"]),
                            candidates[0])
    before = paragraph["texto"]
    schema = {"type": "object", "properties": {"texto": {"type": "string", "minLength": 1,
               "maxLength": max(120, len(before) * 2)}}, "required": ["texto"]}
    def validate(data):
        contracts._exigir(isinstance(data.get("texto"), str) and data["texto"].strip(), "Falta el diálogo revisado.")
        from copy import deepcopy
        candidate = deepcopy(script)
        candidate["parrafos"][index]["texto"] = data["texto"]
        result = registro.verificar_guion(brief, candidate)
        contracts._exigir(result["ok"], "; ".join(result["problemas"]))
    revised = llm.pedir_validado(llm.cargar_prompt("v1_revision_registro.md"),
        json.dumps({"original": before, "registro": reg, "tono": brief["forma"]["tono"],
                    "hallazgos": check["problemas"]}, ensure_ascii=False), validate,
        esquema=schema, estructurado=True, modelo=llm.MODEL_WRITE, temperatura=0.2)
    paragraph["texto"] = revised["texto"]
    return [{"kind": "register_revision", "original_text": before,
             "updated_text": revised["texto"], "level": "T4", "origin": "catalogo_editorial_y_revision_ia"}]


def _normalizar_parrafos(crudos: list[dict], brief: dict | None = None,
                         escaleta: dict | None = None) -> list[dict]:
    from .. import espacio as esp_mod

    breve = brief or {}
    # espacio de referencia: el del briefing si está fijo, o el de la escaleta
    base = None
    esp_brief = breve.get("espacio") or {}
    if esp_brief.get("modo") == "fijo":
        base = {k: esp_brief[k] for k in ("tipo", "local", "momento")}
    if base is None and escaleta:
        beats = escaleta.get("beats") or []
        if beats and isinstance(beats[0].get("espacio"), dict):
            base = beats[0]["espacio"]

    salida = []
    for p in crudos:
        tipo = normalizar_tipo(tomar_campo(p, ("tipo", "type", "elemento", "elemento_tipo")))
        texto = tomar_campo(p, ("texto", "text", "contenido", "content", "value", "linea"))
        if not tipo or not texto:
            continue
        limpio = {"tipo": tipo, "texto": texto}

        if tipo == "scene_heading":
            crudo_esp = tomar_campo(p, ("espacio", "space", "setting", "escena"), None)
            esp = None
            if isinstance(crudo_esp, dict):
                esp = esp_mod.construir(
                    crudo_esp.get("tipo", "INT"),
                    crudo_esp.get("local", ""),
                    crudo_esp.get("momento", "DÍA"))
            elif isinstance(crudo_esp, str) and crudo_esp.strip():
                esp = esp_mod.extraer_del_texto(crudo_esp)
            if esp is None:
                esp = esp_mod.extraer_del_texto(texto)
            if esp is None:
                esp = dict(base) if base else None
            if esp_brief.get("modo") == "fijo":
                esp = dict(base)
            if esp:
                # el encabezado se reescribe con el formato del oficio
                prefijo = ""
                if "HOOK" in str(texto).upper():
                    prefijo = "HOOK — "
                elif "CIERRE" in str(texto).upper():
                    prefijo = "CIERRE — "
                limpio["espacio"] = esp
                limpio["texto"] = prefijo + esp_mod.encabezado(esp)

        tc = tomar_campo(p, ("tc", "timecode", "t", "time"), "")
        if tc:
            limpio["tc"] = tc
        salida.append(limpio)
    return salida


def ejecutar(brief: dict, ficha: dict, premisa: dict, escaleta: dict,
             persona_txt: str, correccion: str | None = None) -> dict:
    from .. import local

    if llm.DRY:
        datos = local.guion(brief, ficha, premisa, escaleta)
    else:
        sistema = llm.cargar_prompt("v10_guion.md")
        minimum_action_chars = (brief["forma"]["duracion_objetivo_s"] * 2
                                if brief["forma"]["duracion_objetivo_s"] >= 60 else 1)
        elenco = ", ".join(p["nombre"] for p in brief["forma"]["participantes"])
        prota = next(p["nombre"] for p in brief["forma"]["participantes"] if p["protagonico"])
        usuario = (
            "BRIEFING OBLIGATORIO\n" + json.dumps(referencias.brief_para_modelo(brief), ensure_ascii=False) + "\n\n"
            + persona_txt + "\n"
            f"MARCA: {brief['marca']['nombre']} — {brief['marca']['producto']}\n"
            f"CIUDAD: {brief['ubicacion'].get('ciudad','')}\n"
            f"PREMISA: {premisa['proposicion']}\n\n"
            "ESCALETA\n" + json.dumps(escaleta["beats"], ensure_ascii=False, indent=2) + "\n\n"
            f"ELENCO (usa estos nombres exactos): {elenco}\n"
            f"PROTAGÓNICO: {prota}\n"
            f"FRASE OBLIGATORIA TEXTUAL: {brief['forma'].get('especificaciones') or '(ninguna)'}\n"
            f"DURACIÓN: {brief['forma']['duracion_objetivo_s']} s\n"
            f"OBJETIVO: {', '.join(brief['objetivo'])}\n"
            f"TIPO: {brief['forma']['tipo']} · TONO: {brief['forma']['tono']}\n"
            f"FRASES PROHIBIDAS: {' / '.join(ficha['lenguaje']['no_diria'])}\n\n"
            "Devuelve un objeto JSON con parrafos y vinculos. Usa tipos en minúscula y con guion bajo:\n"
            '{"parrafos": [{"tipo": "scene_heading", "tc": "00:00", "texto": ""}, '
            '{"tipo": "action", "texto": ""}, {"tipo": "character", "texto": ""}, '
            '{"tipo": "parenthetical", "texto": ""}, {"tipo": "dialogue", "texto": ""}, '
            '{"tipo": "transition", "texto": ""}, {"tipo": "title", "texto": ""}], "vinculos": []}\n'
            "Tipos permitidos: scene_heading, action, character, parenthetical, "
            "dialogue, transition, title. No inventes otros."
        )
        from .. import registro
        location = brief["ubicacion"]
        usuario += "\n\n" + json.dumps({"registro_linguistico": registro.obtener(
            location.get("pais", ""), location.get("provincia", ""), location.get("ciudad", ""))},
            ensure_ascii=False)
        usuario += "\n\n" + registro.bloque_prompt(registro.obtener(
            location.get("pais", ""), location.get("provincia", ""), location.get("ciudad", "")),
            brief["forma"]["tono"])
        from .p6_qa import presupuesto_material
        usuario += "\n\n" + json.dumps({"presupuesto_de_desarrollo": presupuesto_material(
            brief["forma"]["duracion_objetivo_s"]), "minimum_action_chars": minimum_action_chars}, ensure_ascii=False)
        if correccion:
            usuario += f"\nCORRECCIÓN OBLIGATORIA DE ESTA VERSIÓN:\n{correccion}\n"

        from ..llm import MODEL_WRITE
        def validate(data):
            contracts.guion(data, brief)
            contracts.validar("p5_respuesta", data)
            for paragraph in data["parrafos"]:
                if paragraph["tipo"] == "action":
                    contracts._exigir(len(paragraph["texto"].strip()) >= minimum_action_chars,
                        f"Desarrolla acciones filmables: mínimo {minimum_action_chars} caracteres por acción "
                        f"para {brief['forma']['duracion_objetivo_s']} s; recibidos {len(paragraph['texto'].strip())}.")
            from .p6_qa import comprobar_cuarta_pared
            wall = comprobar_cuarta_pared(brief, data, escaleta)
            contracts._exigir(wall["ok"], wall["requisito"])
            evidence.require_script_links(data.get("vinculos"), data["parrafos"], escaleta,
                                          premisa.get("afirmaciones", []))
        from copy import deepcopy
        schema = deepcopy(contracts._schema("p5_respuesta"))
        links_schema = schema["properties"]["vinculos"]["items"]["properties"]
        if premisa.get("afirmaciones"):
            links_schema["afirmaciones"]["items"]["enum"] = premisa["afirmaciones"]
        starts = [beat["tc_in"] for beat in escaleta["beats"]]
        links_schema["beat"]["enum"] = starts
        schema["properties"]["parrafos"]["items"]["properties"]["tc"]["enum"] = [None, *starts]
        if minimum_action_chars > 1:
            action = deepcopy(schema["properties"]["parrafos"]["items"])
            other = deepcopy(action)
            action["properties"]["tipo"]["enum"] = ["action"]
            action["properties"]["texto"]["minLength"] = minimum_action_chars
            other["properties"]["tipo"]["enum"] = sorted(contracts.TIPOS_VALIDOS - {"action"})
            schema["properties"]["parrafos"]["items"] = {"anyOf": [action, other]}
        crudo = llm.pedir_validado(sistema, usuario,
            validate, esquema=schema, estructurado=True, modelo=MODEL_WRITE,
            seco=None, temperatura=0.35 if correccion else 0.65)
        datos = {"parrafos": crudo["parrafos"], "vinculos": crudo.get("vinculos", [])}

    changes = _bind_audience_actor(brief, ficha, datos)
    changes.extend(_compile_literal(brief, datos, escaleta))
    if not llm.DRY:
        changes.extend(_revise_register(brief, datos))
    datos["compiler_changes"] = changes

    datos["parrafos"] = _normalizar_parrafos(datos.get("parrafos", []), brief, escaleta)
    if not datos.get("parrafos"):
        raise contracts.ContratoInvalido(
            "El modelo no devolvió ningún párrafo de guion. Vuelve a intentarlo.")

    # normalización del elenco: mayúsculas conservando tildes
    elenco_up = {p["nombre"].upper(): p["nombre"].upper()
                 for p in brief["forma"]["participantes"]}
    for par in datos["parrafos"]:
        if par.get("tipo") == "character":
            t = par["texto"].strip().upper()
            par["texto"] = elenco_up.get(t, t)

    # fusión de bloques consecutivos del mismo personaje
    limpio = []
    for par in datos["parrafos"]:
        if (par["tipo"] == "character" and limpio
                and limpio[-1]["tipo"] == "character"
                and limpio[-1]["texto"].strip().upper() == par["texto"].strip().upper()):
            continue
        if (par["tipo"] == "character" and len(limpio) >= 2
                and limpio[-1]["tipo"] == "dialogue"
                and limpio[-2]["tipo"] == "character"
                and limpio[-2]["texto"].strip().upper() == par["texto"].strip().upper()):
            continue
        limpio.append(par)
    datos["parrafos"] = limpio

    datos.setdefault("meta", {})
    from .. import registro
    location = brief["ubicacion"]
    reg = registro.obtener(location.get("pais", ""), location.get("provincia", ""),
                           location.get("ciudad", ""))
    datos["meta"].update({
        "duracion_objetivo_s": brief["forma"]["duracion_objetivo_s"],
        "tipo": brief["forma"]["tipo"],
        "tono": brief["forma"]["tono"],
        "registro": "español neutro" if brief["forma"]["tono"] == "neutro" else reg["registro"],
        "tratamiento": "tú / usted" if brief["forma"]["tono"] == "neutro" else reg["tratamiento"],
        "nivel_global": peor([ficha["confianza"]["nivel_global"], premisa.get("nivel", "T4")]),
    })

    datos["trazabilidad"] = {
        "premisa": premisa["id"],
        "razon_estrategica": premisa.get("razon_estrategica", ""),
        "referencias_creativas": premisa.get("referencias_creativas", []),
        "afirmaciones": premisa.get("afirmaciones", []),
        "vinculos": evidence.require_script_links(datos.pop("vinculos", []), limpio, escaleta,
                                                  premisa.get("afirmaciones", [])),
    }
    contracts.guion(datos, brief)
    return datos

