"""Procedencia de afirmaciones y vínculos propuestos por el modelo."""
from __future__ import annotations

import json

from .levels import peor

FIELDS = {
    "perfil": ("edad", "ocupacion", "barrio"),
    "consumo": ("cuando", "donde", "dispositivo"),
    "conflicto": ("problema", "objecion", "detonante"),
    "lenguaje": ("diria", "no_diria"),
    "anti_persona": ("quien_no_es",),
}


def annotate(persona, sources):
    references = persona.pop("referencias", {})
    if not isinstance(references, dict):
        references = {}
    by_id = {f"E{i}": source for i, source in enumerate(sources, 1)}
    claims = {}
    for block, fields in FIELDS.items():
        for field in fields:
            key = f"{block}.{field}"
            link = references.get(key)
            source_id = link.get("id") if isinstance(link, dict) else None
            source = by_id.get(source_id) if isinstance(source_id, str) else None
            quote = link.get("fragmento") if isinstance(link, dict) else None
            supported = (
                source is not None and isinstance(quote, str) and quote.strip()
                and quote.strip() in source["fragmento"]
                and persona[block][field] not in ("", [], None)
            )
            claims[key] = {
                "afirmacion": persona[block][field],
                "origen": source["origen"] if supported else "inferencia_ia",
                "nivel": ("T1" if source["origen"] == "declaracion_dueno" else "T2")
                if supported else "T4",
                "respaldo": {**source, "id": source_id, "fragmento": quote.strip()}
                if supported else None,
                "veracidad": "sin_verificacion",
            }
        persona[block]["nivel"] = peor(
            claims[f"{block}.{field}"]["nivel"] for field in fields
        )
    persona["afirmaciones"] = claims


def context(persona):
    claims = persona.get("afirmaciones", {})
    return json.dumps(claims, ensure_ascii=False)


def valid_refs(value, allowed):
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(key for key in value if isinstance(key, str) and key in allowed))


def claim_ids(persona):
    """IDs de campos existentes, incluso cuando todos son hipótesis T4."""
    return {f"{block}.{field}" for block, fields in FIELDS.items() for field in fields
            if field in persona.get(block, {})}


def require_refs(value, allowed, label, *, required=False):
    from .contracts import _exigir
    _exigir(isinstance(value, list) and all(isinstance(key, str) for key in value),
            f"{label}: declara una lista de IDs de audiencia.")
    invalid = sorted(set(value) - set(allowed))
    _exigir(not invalid, f"{label}: IDs de audiencia inexistentes: {invalid}. "
            f"Usa solamente {sorted(allowed)}; A, B y C son premisas, no afirmaciones.")
    _exigir(not required or bool(value), f"{label}: falta vincular una afirmación de audiencia.")


def paragraph_beats(paragraphs, outline):
    """Asocia cada párrafo con el intervalo real de su encabezado/timecode."""
    def seconds(tc):
        minute, second = tc.split(":")
        return int(minute) * 60 + int(second)
    current = None
    result = []
    for paragraph in paragraphs:
        if paragraph.get("tc"):
            current = paragraph["tc"]
        owner = None
        if current is not None:
            try:
                instant = seconds(current)
                owner = next((beat["tc_in"] for beat in outline["beats"]
                              if seconds(beat["tc_in"]) <= instant < seconds(beat["tc_out"])), None)
            except (ValueError, KeyError, AttributeError):
                pass
        result.append(owner)
    return result


def script_links(raw, paragraphs, outline, allowed=None):
    """Conserva enlaces propuestos con un beat y un fragmento existentes."""
    beats = {beat["tc_in"]: beat.get("afirmaciones", []) for beat in outline["beats"]}
    canonical = {f"{block}.{field}" for block, fields in FIELDS.items() for field in fields}
    allowed = canonical if allowed is None else canonical & set(allowed)
    owners = paragraph_beats(paragraphs, outline)
    links = []
    if not isinstance(raw, list):
        return links
    for link in raw:
        if not isinstance(link, dict):
            continue
        beat = link.get("beat")
        fragment = link.get("fragmento")
        if not isinstance(beat, str) or not isinstance(fragment, str) or not fragment.strip():
            continue
        refs = valid_refs(link.get("afirmaciones"), set(beats.get(beat, [])) & allowed)
        matches = [i for i, paragraph in enumerate(paragraphs)
                   if paragraph["tipo"] in {"action", "dialogue", "title"}
                   and owners[i] == beat
                   and fragment.strip() in paragraph["texto"]]
        if refs and len(matches) == 1:
            links.append({"beat": beat, "parrafo": matches[0], "afirmaciones": refs,
                          "fragmento": fragment.strip(), "estado": "propuesto"})
    return links


def require_outline_refs(data, allowed):
    from .contracts import _exigir
    used = set()
    for index, beat in enumerate(data["beats"]):
        refs = beat.get("afirmaciones")
        require_refs(refs, allowed, f"Beat {index}")
        used.update(refs)
    _exigir(not allowed or set(allowed) <= used,
            "La escaleta debe materializar los IDs de audiencia de la premisa elegida. "
            f"Faltan {sorted(set(allowed) - used)}; ya vinculados {sorted(used)}.")


def require_script_links(raw, paragraphs, outline, allowed):
    from .contracts import _exigir
    _exigir(isinstance(raw, list), "Declara vinculos con beat, afirmaciones y cita literal.")
    for index, link in enumerate(raw):
        _exigir(isinstance(link, dict), f"Vínculo {index}: debe ser un objeto.")
        require_refs(link.get("afirmaciones"), allowed, f"Vínculo {index}", required=True)
    resolved = script_links(raw, paragraphs, outline, allowed)
    invalid = [{"indice": index, "beat": link.get("beat"), "fragmento": link.get("fragmento")}
               for index, link in enumerate(raw)
               if not script_links([link], paragraphs, outline, allowed)]
    _exigir(len(resolved) == len(raw),
            "Un vínculo no corresponde a un beat, a sus IDs o a una cita única del párrafo de ese beat. "
            + json.dumps(invalid, ensure_ascii=False))
    used = {key for link in resolved for key in link["afirmaciones"]}
    _exigir(not allowed or set(allowed) <= used,
            "Faltan vínculos literales que materialicen los IDs de la premisa en el guion. "
            f"Faltan {sorted(set(allowed) - used)}; ya vinculados {sorted(used)}.")
    return resolved
