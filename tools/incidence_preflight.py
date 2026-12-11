"""Comprobaciones previas, fuera de E1–E5; nunca muestra credenciales."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from core import llm


def main():
    folder = Path("output/incidencia-2026-12-11-prerrequisitos")
    folder.mkdir(parents=True, exist_ok=True)
    record = {"date_utc": datetime.now(timezone.utc).isoformat()}
    llm.DRY = False
    llm.MAX_COST = 2.0
    # Es una comprobación explícita, incluso si producción mantiene búsqueda apagada.
    os.environ["STORIDEX_RESEARCH_ENABLED"] = "true"
    try:
        available = {model.id for model in llm._cliente().models.list()}
        wanted = {"intermediate": "gpt-4o-mini-2024-07-18",
                  "writing": "gpt-4o-2024-08-06"}
        missing = set(wanted.values()) - available
        if missing:
            raise RuntimeError("Snapshots no disponibles: " + ", ".join(sorted(missing)))
        record["models"] = wanted
        record["model_check"] = "snapshots enumerados por la cuenta; no generación de prueba"
    except Exception as exc:
        record["openai_error"] = {"type": type(exc).__name__, "message": safe(str(exc))}
        (folder / "preflight.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
        raise
    try:
        with llm.auditar(folder):
            response = llm.investigar(llm.cargar_prompt("v2_research.md"), json.dumps({
                "marca": {"nombre": "Café Tomebamba", "producto": "Café de especialidad tostado en Cuenca"},
                "ubicacion": {"pais": "Ecuador", "ciudad": "Cuenca"},
                "competencia": {"modo": "ambas"}}, ensure_ascii=False))
        record["grounding_probe"] = {"available": bool(response.fuentes),
                                     "model": response.modelo, "sources": response.fuentes,
                                     "estimated_cost_usd": response.coste}
    except Exception as exc:
        record["grounding_probe"] = {"available": False, "model": llm.MODEL_RESEARCH,
                                     "error_type": type(exc).__name__, "error": safe(str(exc))}
    record["experiment_grounding"] = False
    record["grounding_condition"] = (
        "Sin nuevas consultas en E1–E5: se reutiliza el dossier sin grounding del piloto. "
        "La disponibilidad del sondeo previo se registra por separado.")
    (folder / "preflight.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
    print(json.dumps(record, ensure_ascii=False, indent=2))


def safe(message):
    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "STORIDEX_PROXY_SECRET"):
        secret = llm._cfg(name)
        if secret:
            message = message.replace(secret, "[REDACTED]")
    return re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", message)


if __name__ == "__main__":
    main()
