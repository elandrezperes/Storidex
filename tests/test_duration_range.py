"""El rango autorizado llega desde P0 hasta las dos estimaciones de P6."""
import json
from pathlib import Path

import pytest

from core import contracts, llm
from core.phases import p1_research, p2_persona, p3_premisas, p4_escaleta, p5_guion, p6_qa


def brief(duration):
    data = json.loads(Path("examples/caso_02_producto.json").read_text())
    data["forma"]["duracion_objetivo_s"] = duration
    return data


@pytest.mark.parametrize("duration", [15, 29, 35, 75, 91, 30.5, True, "90"])
def test_reject_duration_outside_range(duration):
    with pytest.raises(contracts.ContratoInvalido, match="30, 45, 60 o 90"):
        contracts.brief(brief(duration))


@pytest.mark.parametrize("duration", [30, 45, 60, 90])
def test_duration_survives_outline_and_qa(duration, monkeypatch):
    monkeypatch.setattr(llm, "DRY", True)
    data = contracts.brief(brief(duration))
    research = p1_research.ejecutar(data)
    persona = p2_persona.ejecutar(data, research)
    context = p2_persona.inyectar(data, persona)
    premise = p3_premisas.ejecutar(data, persona, research, context)["premisas"][0]
    outline = p4_escaleta.ejecutar(data, premise, context)
    script = p5_guion.ejecutar(data, persona, premise, outline, context)
    qa = p6_qa.ejecutar(data, persona, script, outline)
    assert outline["duracion_estimada_s"] == duration
    assert script["meta"]["duracion_objetivo_s"] == duration
    assert qa["duracion"]["por_timecodes_s"] == duration
    assert qa["duracion"]["objetivo_s"] == duration
    assert qa["duracion"]["timecodes_dentro_de_rango"]
    # Este generador seco no desarrolla suficiente material para 90 s.
    # Tener timecodes correctos ya no debe hacerlo pasar como duración suficiente.
    if duration == 90:
        assert qa["duracion"]["material_insuficiente"]
        assert not qa["duracion"]["dentro_de_rango"]
    else:
        assert qa["duracion"]["dentro_de_rango"]
    assert "por_paginas_s" in qa["duracion"]
