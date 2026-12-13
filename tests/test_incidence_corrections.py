"""Regresiones de los defectos observados; no reescribe ni necesita el experimento."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import contracts, evidence, llm, local, registro
from core.phases import p2_persona, p3_premisas, p4_escaleta, p5_guion, p6_qa


@pytest.fixture
def context(monkeypatch):
    monkeypatch.setattr(llm, "DRY", True)
    brief = json.loads(Path("examples/caso_02_producto.json").read_text())
    brief["forma"]["tono"] = "neutro"
    persona = p2_persona.ejecutar(brief, local.research(brief))
    premise = local.premisas(brief, persona)["premisas"][0]
    text = p2_persona.inyectar(brief, persona)
    outline = p4_escaleta.ejecutar(brief, premise, text)
    return brief, persona, premise, outline, text


def replies(monkeypatch, values):
    values = iter(values)
    calls = []

    def call(system, user, **kwargs):
        calls.append((system.version, user))
        return llm.Respuesta(json.dumps(next(values)), "fixture")

    monkeypatch.setattr(llm, "DRY", False)
    monkeypatch.setattr(llm, "pedir_json", call)
    return calls


def test_empty_premise_references_retry_instead_of_disappearing(context, monkeypatch):
    brief, persona, _, _, text = context
    valid = local.premisas(brief, persona)
    invalid = deepcopy(valid)
    invalid["premisas"][0]["afirmaciones"] = []
    calls = replies(monkeypatch, [invalid, valid])
    result = p3_premisas.ejecutar(brief, persona, {}, text)
    assert len(calls) == 2
    assert all(call[0] == "v5_premisas.md" for call in calls)
    assert '"participantes"' in calls[0][1] and "Mateo" in calls[0][1]
    assert result["premisas"][0]["afirmaciones"] == ["conflicto.problema"]


def test_premise_id_is_not_an_audience_claim(context, monkeypatch):
    brief, persona, premise, outline, text = context
    idea = {"beats": [{key: value for key, value in beat.items() if key not in ("tc_in", "tc_out")}
                      for beat in outline["beats"]]}
    invalid = deepcopy(idea)
    invalid["beats"][0]["afirmaciones"] = ["A"]
    calls = replies(monkeypatch, [invalid, idea])
    result = p4_escaleta.ejecutar(brief, premise, text)
    assert len(calls) == 2 and "IDs de audiencia inexistentes" in calls[1][1]
    assert "previous_response" in calls[1][1]
    assert all("A" not in beat["afirmaciones"] for beat in result["beats"])


def test_plan_is_constructed_without_changing_creative_beats(context, monkeypatch):
    brief, persona, premise, outline, text = context
    brief["forma"]["duracion_objetivo_s"] = 90
    idea = {"beats": [{key: value for key, value in beat.items() if key not in ("tc_in", "tc_out")}
                      for beat in outline["beats"]]}
    replies(monkeypatch, [idea])
    result = p4_escaleta.ejecutar(brief, premise, text)
    assert result["beats"][0]["tc_out"] == "00:03"
    assert result["beats"][-1]["tc_out"] == "01:30"
    assert all(a["tc_out"] == b["tc_in"] for a, b in zip(result["beats"], result["beats"][1:]))
    assert [b["descripcion"] for b in result["beats"]] == [b["descripcion"] for b in idea["beats"]]
    assert [b["afirmaciones"] for b in result["beats"]] == [b["afirmaciones"] for b in idea["beats"]]
    assert result["planificacion"]["medicion_realizada"] is False


def test_link_must_resolve_claim_beat_and_exact_paragraph():
    outline = {"beats": [
        {"tc_in": "00:00", "tc_out": "00:03", "afirmaciones": ["conflicto.problema"]},
        {"tc_in": "00:03", "tc_out": "00:30", "afirmaciones": ["conflicto.problema"]}]}
    paragraphs = [{"tipo": "scene_heading", "tc": "00:00", "texto": "INT. LOCAL. DÍA."},
                  {"tipo": "dialogue", "texto": "No sé qué elegir."}]
    valid = {"beat": "00:00", "afirmaciones": ["conflicto.problema"], "fragmento": "No sé qué elegir."}
    assert evidence.require_script_links([valid], paragraphs, outline, ["conflicto.problema"])[0]["parrafo"] == 1
    for bad in ({**valid, "afirmaciones": ["A"]}, {**valid, "beat": "00:03"},
                {**valid, "fragmento": "Una cita que no existe"}):
        with pytest.raises(contracts.ContratoInvalido):
            evidence.require_script_links([bad], paragraphs, outline, ["conflicto.problema"])
    assert not evidence.script_links([{**valid, "afirmaciones": ["A"]}], paragraphs, outline)
    with pytest.raises(contracts.ContratoInvalido):
        evidence.require_script_links([], paragraphs, outline, ["conflicto.problema"])
    with pytest.raises(contracts.ContratoInvalido, match="Faltan.*consumo.cuando"):
        evidence.require_outline_refs(outline, ["conflicto.problema", "consumo.cuando"])


def test_p5_retries_missing_links_and_preserves_valid_chain(context, monkeypatch):
    brief, persona, premise, outline, text = context
    valid = local.guion(brief, persona, premise, outline)
    invalid = deepcopy(valid)
    invalid["vinculos"] = []
    calls = replies(monkeypatch, [invalid, valid])
    result = p5_guion.ejecutar(brief, persona, premise, outline, text)
    assert len(calls) == 2
    assert "presupuesto_de_desarrollo" in calls[0][1]
    link = result["trazabilidad"]["vinculos"][0]
    assert link["afirmaciones"] == ["conflicto.problema"]
    assert link["fragmento"] in result["parrafos"][link["parrafo"]]["texto"]
    assert result["meta"]["registro"] == "español neutro"


@pytest.mark.parametrize("tone,text,expected", [
    ("marcado", "De ley, hago una pausa.", True),
    ("marcado", "Hago una pausa.", False),
    ("neutro", "Hago una pausa.", True),
    ("neutro", "De ley, hago una pausa.", False),
])
def test_tone_checks_multiword_marker_in_actual_dialogue(context, tone, text, expected):
    brief = deepcopy(context[0])
    brief["forma"]["tono"] = tone
    brief["ubicacion"]["pais"] = "EC"
    result = registro.verificar_guion(brief, {"parrafos": [{"tipo": "dialogue", "texto": text}]})
    assert result["ok"] is expected
    assert result["catalogo_disponible"]


def test_mandatory_local_phrase_neither_breaks_neutral_nor_proves_marked(context):
    brief = deepcopy(context[0])
    brief["forma"]["especificaciones"] = "Vos elegís"
    script = {"parrafos": [{"tipo": "dialogue", "texto": "Vos elegís. Hago una pausa."}]}
    assert registro.verificar_guion(brief, script)["ok"]
    brief["forma"]["tono"] = "marcado"
    assert not registro.verificar_guion(brief, script)["ok"]
    assert not registro.verificar("El código de leyenda.", registro.obtener("EC", "Azuay"), "marcado")["ok"]


def test_p5_cannot_accept_marked_metadata_without_a_marker(context, monkeypatch):
    brief, persona, premise, outline, text = context
    brief["forma"]["tono"] = "marcado"
    valid = local.guion(brief, persona, premise, outline)
    invalid = deepcopy(valid)
    for paragraph in invalid["parrafos"]:
        if paragraph["tipo"] == "dialogue":
            paragraph["texto"] = paragraph["texto"].replace("De ley, ", "")
    free = next(p["texto"] for p in invalid["parrafos"] if p["tipo"] == "dialogue")
    calls = replies(monkeypatch, [invalid, {"texto": "De ley, " + free}])
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    assert len(calls) == 2 and calls[1][0] == "v1_revision_registro.md"
    assert registro.verificar_guion(brief, script)["marcadores_encontrados"] == ["de ley"]
    assert script["compiler_changes"][0]["kind"] == "register_revision"


def test_mandatory_phrase_is_compiled_from_t1_without_fabricating_audience_links(context, monkeypatch):
    brief, persona, premise, outline, text = context
    raw = local.guion(brief, persona, premise, outline)
    phrase = brief["forma"]["especificaciones"]
    raw["parrafos"] = [p for p in raw["parrafos"] if not (p["tipo"] == "dialogue" and phrase in p["texto"])]
    calls = replies(monkeypatch, [raw])
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    assert len(calls) == 1
    assert any(p["tipo"] == "dialogue" and p["texto"] == phrase for p in script["parrafos"])
    assert script["compiler_changes"] == [{"kind": "mandatory_phrase", "origin": "P0.forma.especificaciones",
                                            "level": "T1", "text": phrase}]
    assert all(phrase not in link["fragmento"] for link in script["trazabilidad"]["vinculos"])


def test_register_rewrite_never_edits_a_traced_quote(context):
    brief = deepcopy(context[0])
    brief["forma"]["tono"] = "marcado"
    script = {"parrafos": [{"tipo": "dialogue", "texto": "No sé qué elegir."}],
              "vinculos": [{"fragmento": "No sé qué elegir."}]}
    with pytest.raises(contracts.ContratoInvalido, match="sin alterar citas trazadas"):
        p5_guion._revise_register(brief, script)


def test_synthetic_audience_name_binds_to_actor_without_renaming_brand(context):
    brief = deepcopy(context[0])
    brief["marca"]["nombre"] = "Café Andrés"
    persona = {"perfil": {"nombre": "Andrés Torres"}}
    script = {"parrafos": [
        {"tipo": "scene_heading", "texto": "INT. CASA DE ANDRÉS. DÍA.", "espacio": {"local": "CASA DE ANDRÉS"}},
        {"tipo": "action", "texto": "Andrés compara Café Andrés en la mesa."}],
        "vinculos": [{"afirmaciones": ["conflicto.problema"], "fragmento": "Andrés compara Café Andrés"}]}
    changes = p5_guion._bind_audience_actor(brief, persona, script)
    assert script["parrafos"][1]["texto"] == "Mateo compara Café Andrés en la mesa."
    assert script["parrafos"][0]["espacio"]["local"] == "CASA DE Mateo"
    assert script["vinculos"][0]["fragmento"] == "Mateo compara Café Andrés"
    assert script["vinculos"][0]["afirmaciones"] == ["conflicto.problema"]
    assert changes[0]["kind"] == "audience_actor_binding"


def test_long_script_contract_requires_developed_actions(context, monkeypatch):
    brief, persona, premise, _, text = context
    brief["forma"]["duracion_objetivo_s"] = 90
    outline = p4_escaleta.ejecutar(brief, premise, text)
    invalid = local.guion(brief, persona, premise, outline)
    valid = deepcopy(invalid)
    detail = (" Mateo compara los empaques sobre la mesa, busca el origen que indica cada etiqueta "
              "y deja a un lado los que no identifican su procedencia. Acerca el paquete elegido para leerlo.")
    for paragraph in valid["parrafos"]:
        if paragraph["tipo"] == "action":
            paragraph["texto"] += detail
    calls = replies(monkeypatch, [invalid, valid])
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    assert len(calls) == 2 and "mínimo 180 caracteres" in calls[1][1]
    assert all(len(p["texto"]) >= 180 for p in script["parrafos"] if p["tipo"] == "action")
    assert "minimum_action_chars" in calls[0][1]


def test_unknown_market_does_not_invent_a_dialect(context):
    brief = deepcopy(context[0])
    brief["ubicacion"] = {"pais": "Sin catálogo", "provincia": "", "ciudad": ""}
    brief["forma"]["tono"] = "marcado"
    result = registro.verificar_guion(brief, {"parrafos": [{"tipo": "dialogue", "texto": "Una pausa."}]})
    assert not result["catalogo_disponible"]
    assert result["detectado"] is None
    assert registro.verificar("Tú puedes elegir.", registro.obtener("Sin catálogo"), "neutro")["ok"]


def test_timecodes_cannot_pass_an_underdeveloped_ninety_second_script(context, monkeypatch):
    brief, persona, premise, _, text = context
    brief["forma"]["duracion_objetivo_s"] = 90
    outline = p4_escaleta.ejecutar(brief, premise, text)
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    # A semantic ok=true must not bypass independent material sufficiency.
    calls = []
    monkeypatch.setattr(llm, "DRY", False)
    monkeypatch.setattr(llm, "pedir_json", lambda *a, **kw: calls.append(a))
    result = p6_qa.revisar_brief(brief, persona, script, outline)
    assert result["duracion"]["timecodes_dentro_de_rango"]
    assert result["duracion"]["material_insuficiente"]
    assert not result["duracion"]["dentro_de_rango"]
    assert any("No basta alargar los timecodes" in message for message in result["hallazgos"])
    assert calls == []
    assert result["duracion"]["medicion_realizada"] is False


def test_qa_rejects_legacy_empty_or_invalid_trace(context):
    brief, persona, premise, outline, text = context
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    for trace in ({"afirmaciones": [], "vinculos": []},
                  {"afirmaciones": ["A"], "vinculos": []}):
        changed = deepcopy(script)
        changed["trazabilidad"] = trace
        qa = p6_qa.ejecutar(brief, persona, changed, outline)
        assert qa["trazabilidad"]["ok"] is False
        assert any("Trazabilidad incompleta" in finding for finding in qa["hallazgos"])


def test_excess_material_cannot_be_downgraded_to_a_warning(context, monkeypatch):
    brief, persona, premise, outline, text = context
    script = p5_guion.ejecutar(brief, persona, premise, outline, text)
    script["parrafos"] += [{"tipo": "dialogue", "texto": "Texto excesivo para el tiempo disponible."}] * 50
    calls = []
    monkeypatch.setattr(llm, "DRY", False)
    monkeypatch.setattr(llm, "pedir_json", lambda *a, **kw: calls.append(a))
    result = p6_qa.revisar_brief(brief, persona, script, outline)
    assert result["duracion"]["excede_material"]
    assert not result["duracion"]["dentro_de_rango"]
    assert any("sobra texto" in message for message in result["hallazgos"])
    assert calls == []


def test_provider_receives_strict_schema_without_leaking_it_into_next_call(monkeypatch, tmp_path):
    schema = {"type": "object", "properties": {"items": {
        "type": "array", "items": {"type": "string", "minLength": 1},
        "minItems": 1, "uniqueItems": True}}, "required": ["items"]}
    original = deepcopy(schema)
    sent = []

    def create(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"items":["dato"]}'))],
                               usage=SimpleNamespace(prompt_tokens=10, completion_tokens=10))

    monkeypatch.setattr(llm, "DRY", False)
    monkeypatch.setattr(llm, "hay_llave", lambda: True)
    monkeypatch.setattr(llm, "_cliente", lambda: SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(create=create))))
    with llm.auditar(tmp_path):
        llm.pedir_validado(llm.Prompt("fixture", "fixture.md"), "JSON", lambda data: None,
                          esquema=schema, estructurado=True)
        llm.pedir_json("fixture", "JSON")
    strict = sent[0]["response_format"]
    assert strict["type"] == "json_schema" and strict["json_schema"]["strict"] is True
    converted = strict["json_schema"]["schema"]
    assert converted["additionalProperties"] is False
    assert converted["properties"]["items"]["minItems"] == 1
    assert "uniqueItems" not in converted["properties"]["items"]
    assert sent[1]["response_format"] == {"type": "json_object"}
    assert schema == original
