"""Validación técnica nueva y separada del experimento, sobre el caso de 90 s.

No modifica las entradas históricas. El directorio nuevo conserva cualquier fallo.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import traceback

from core import llm
from tools.incidence import digest, execute, now, read, source_hashes, write


def main(args):
    root = Path(__file__).resolve().parents[1]
    source = Path(args.source).resolve()
    output = Path(args.output).resolve()
    if output == source.parent or source.parent in output.parents:
        raise ValueError("La validación nueva debe guardarse fuera del experimento histórico.")
    inputs = {name: deepcopy(read(source / "entradas" / f"{name}.json"))
              for name in ("brief", "persona", "research")}
    llm.DRY = False
    llm.MAX_COST = 2.0
    llm.OUTPUT_LIMIT = 6000
    llm.MODEL_MID, llm.MODEL_WRITE = "gpt-4o-mini-2024-07-18", "gpt-4o-2024-08-06"
    llm.PRECIOS[llm.MODEL_MID] = llm.PRECIOS["gpt-4o-mini"]
    llm.PRECIOS[llm.MODEL_WRITE] = llm.PRECIOS["gpt-4o"]
    os.environ["STORIDEX_RESEARCH_ENABLED"] = "false"
    if not llm.hay_llave():
        raise RuntimeError("No hay clave autorizada disponible.")
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"kind": "post_experiment_technical_validation", "date_utc": now(),
                "code_commit": args.code_commit, "historical_source": str(source),
                "source_files_sha256": source_hashes(root),
                "input_sha256": {name: digest(value) for name, value in inputs.items()},
                "models": {"intermediate": llm.MODEL_MID, "writing": llm.MODEL_WRITE},
                "budget_per_execution_usd": 2, "max_output_tokens": 6000, "seed": None,
                "premise_selection": "A", "grounding": False,
                "status": "running", "approved_internal": None,
                "scope": "Verificación técnica posterior; no sustituye E5 ni prueba calidad o superioridad."}
    for name, value in inputs.items():
        write(output / "entradas" / f"{name}.json", value)
    write(output / "manifest.json", manifest)
    try:
        manifest["approved_internal"] = execute(output, inputs, manifest)
        manifest["status"] = "complete"
    except Exception as exc:
        manifest["status"] = "failed"
        manifest["error"] = {"type": type(exc).__name__, "message": str(exc),
                             "traceback": traceback.format_exc()}
        write(output / "detencion.json", manifest["error"])
    finally:
        trace = read(output / "trace.json", {})
        manifest["estimated_cost_usd"] = trace.get("costo_estimado", 0)
        manifest["tokens"] = trace.get("tokens", {})
        manifest["finished_at_utc"] = now()
        write(output / "manifest.json", manifest)
        if not (output / "errors.json").exists():
            write(output / "errors.json", [])
    print(json.dumps({key: value for key, value in manifest.items()
                      if key in ("status", "approved_internal", "error", "estimated_cost_usd")},
                     ensure_ascii=False, indent=2))
    return 0 if manifest["approved_internal"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--code-commit", required=True)
    raise SystemExit(main(parser.parse_args()))
