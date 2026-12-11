"""Controles del experimento: no confundir réplicas, factores ni enlaces."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import llm
from core.phases import p0_brief, p1_research, p2_persona
from tools.incidence import conditions, digest, verify_controls, write
from tools import incidence
from tools.incidence_analysis import distance, linked


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "DRY", True)
    brief = json.loads(Path("examples/caso_02_producto.json").read_text())
    brief, _ = p0_brief.ejecutar(brief, str(tmp_path / "runs"))
    research = p1_research.ejecutar(brief)
    persona = p2_persona.ejecutar(brief, research)
    for name, data in (("brief", brief), ("research", research), ("persona", persona)):
        write(tmp_path / f"{name}.json", data)
    return conditions(tmp_path)


def test_exact_replica_and_one_factor(frozen):
    verify_controls(frozen)
    assert digest(frozen["E1"]) == digest(frozen["E2"])
    assert frozen["E5"]["brief"]["forma"]["duracion_objetivo_s"] == 90
    assert frozen["E3"]["persona"]["cobertura"] == frozen["E1"]["persona"]["cobertura"]
    wrong = deepcopy(frozen)
    wrong["E4"]["persona"]["perfil"]["edad"] += 1
    with pytest.raises(AssertionError):
        verify_controls(wrong)


def test_distance_including_exact_replica():
    assert distance("mismo texto", "mismo texto") == 0
    assert distance("uno dos", "uno tres") == 0.5
    assert distance("", "") == 0
    assert distance("uno", "dos") == 1


def test_trace_requires_existing_link_and_changed_claim():
    person = {"afirmaciones": {"conflicto.problema": {}}}
    outline = {"beats": [{"tc_in": "00:00", "afirmaciones": ["conflicto.problema"]}]}
    script = {"trazabilidad": {"afirmaciones": ["conflicto.problema"], "vinculos": [{
        "beat": "00:00", "parrafo": 1, "fragmento": "taza fría", "afirmaciones": ["conflicto.problema"]}]}}
    assert linked(person, {}, outline, script, "P5", 1, "Esta taza fría")
    assert not linked(person, {}, outline, script, "P5", 0, "Esta taza fría")
    assert not linked(person, {}, outline, script, "P5", 1, "otra frase")
    script["trazabilidad"]["vinculos"][0]["beat"] = "99:99"
    assert not linked(person, {}, outline, script, "P5", 1, "Esta taza fría")


def test_fatal_failure_stops_without_replacing_execution(frozen, tmp_path, monkeypatch):
    inputs = tmp_path / "inputs"
    for name, data in frozen["E1"].items():
        filename = "persona" if name == "persona" else "brief" if name == "brief" else "research"
        write(inputs / f"{filename}.json", data)
    preflight = tmp_path / "preflight.json"
    write(preflight, {"models": {"intermediate": "gpt-4o-mini-2024-07-18",
                                "writing": "gpt-4o-2024-08-06"}})
    calls = []

    def fail(directory, data, manifest):
        calls.append(directory.name)
        raise RuntimeError("fallo deliberado de prueba")

    for field in ("DRY", "MAX_COST", "OUTPUT_LIMIT", "MODEL_MID", "MODEL_WRITE", "PRECIOS"):
        monkeypatch.setattr(llm, field, deepcopy(getattr(llm, field)))
    monkeypatch.setenv("STORIDEX_RESEARCH_ENABLED", "false")
    monkeypatch.setattr(incidence, "execute", fail)
    args = SimpleNamespace(pilot=str(inputs), preflight=str(preflight),
                           output=str(tmp_path / "output"), budget=2.0,
                           code_commit="dry-test", live=False)
    assert incidence.run(args) == 1
    assert calls == ["E1"]
    output = Path(args.output)
    assert json.loads((output / "E1/manifest.json").read_text())["status"] == "stopped"
    assert json.loads((output / "E2/manifest.json").read_text())["status"] == "planned"
    assert (output / "E1/detencion.json").exists()
    with pytest.raises(FileExistsError):
        incidence.run(args)
