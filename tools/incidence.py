"""OFAT sobre artefactos congelados. No relanza ni sustituye una ejecución.

python -m tools.incidence --pilot <directorio del run> --preflight <json>
    --output output/incidencia-2026-12-11 --code-commit <sha> --live
Sin --live, el ensayo se identifica como seco y no constituye evidencia experimental.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import traceback
from xml.etree import ElementTree

from core import contracts, export_fdx, export_pdf, llm
from core.phases import p2_persona, p3_premisas, p4_escaleta, p5_guion
import sites_backend

CHANGED_CLAIMS = ("conflicto.problema", "conflicto.detonante", "anti_persona.quien_no_es")
LEVELS = {
    "E1": ("base", "persona piloto; marcado; 30 s", "persona piloto; marcado; 30 s"),
    "E2": ("replica", "mismos insumos y parámetros que E1", "mismos insumos y parámetros que E1"),
    "E3": ("V1_audiencia", "elección entre ofertas / origen / exclusión por precio",
           "pausa de trabajo / taza recién hecha / exclusión de ritual prolongado"),
    "E4": ("V2_tono", "marcado", "neutro"),
    "E5": ("V3_duracion", "30 s", "90 s"),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def differences(left, right, prefix=""):
    if isinstance(left, dict) and isinstance(right, dict):
        return [path for key in sorted(left.keys() | right.keys())
                for path in differences(left.get(key), right.get(key),
                                        f"{prefix}.{key}".strip("."))]
    return [] if left == right else [prefix]


def conditions(pilot):
    original = read(pilot / "brief.json")
    research = read(pilot / "research.json")
    person = read(pilot / "persona.json")
    base = deepcopy(original)
    base["forma"]["duracion_objetivo_s"] = 30
    base["restricciones"]["duracion_objetivo_s"] = 30
    alternative = deepcopy(person)
    changes = {
        "conflicto.problema": "El café de la mañana se me enfría mientras trabajo y termino dejándolo a medias.",
        "conflicto.detonante": "Terminar una tarea y hacer una pausa breve para preparar una taza recién hecha.",
        "anti_persona.quien_no_es": "Quien disfruta alargar la preparación del café como un ritual sin límite de tiempo.",
    }
    for key, value in changes.items():
        block, field = key.split(".")
        alternative[block][field] = value
        alternative["afirmaciones"][key]["afirmacion"] = value
    result = {}
    for execution in LEVELS:
        brief, persona = deepcopy(base), deepcopy(person)
        if execution == "E3":
            persona = deepcopy(alternative)
        elif execution == "E4":
            brief["forma"]["tono"] = "neutro"
            brief["restricciones"]["tono"] = "neutro"
        elif execution == "E5":
            brief["forma"]["duracion_objetivo_s"] = 90
            brief["restricciones"]["duracion_objetivo_s"] = 90
        contracts.brief(brief)
        contracts.persona(persona, brief)
        result[execution] = {"brief": brief, "persona": persona, "research": deepcopy(research)}
    verify_controls(result)
    return result


def verify_controls(items):
    base = items["E1"]
    assert items["E2"] == base, "La réplica debe tener entradas idénticas."
    permitted = {
        "E1": set(), "E2": set(),
        "E3": {f"persona.{key}" for key in CHANGED_CLAIMS}
              | {f"persona.afirmaciones.{key}.afirmacion" for key in CHANGED_CLAIMS},
        "E4": {"brief.forma.tono", "brief.restricciones.tono"},
        "E5": {"brief.forma.duracion_objetivo_s", "brief.restricciones.duracion_objetivo_s"},
    }
    for execution, inputs in items.items():
        assert set(differences(base, inputs)) == permitted[execution], execution


def source_hashes(root):
    paths = [*root.glob("core/**/*.py"), *root.glob("core/prompts/*.md"),
             *root.glob("core/**/*.json"),
             *root.glob("tools/incidence*.py"), root / "sites_backend.py"]
    return {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in sorted(paths)}


@contextmanager
def record_provider(directory, manifest):
    """Observa las llamadas existentes, sin cambiar sus mensajes ni parámetros."""
    original = llm._pedir_openai
    events = []

    def observed(system, user, model, temperature):
        event = {"id": f"call-{len(events) + 1:03}", "date_utc": now(),
                 "response_format": llm._OUTPUT_SCHEMA.get() or {"type": "json_object"},
                 "model_requested": model, "temperature": temperature,
                 "seed": None, "seed_condition": "no enviada; comportamiento existente",
                 "output_limit": llm._presupuesto(model, system, user),
                 "prompt_version": getattr(system, "version", None),
                 "system_sha256": sha256(str(system).encode()).hexdigest(),
                 "user_sha256": sha256(user.encode()).hexdigest()}
        events.append(event)
        # Se conservan también las entradas literales para reconstruir cada llamada.
        write(directory / "llamadas" / f"{event['id']}_entrada.json",
              {"system": str(system), "user": user, **event})
        try:
            name, response = original(system, user, model, temperature)
            event.update({"model_returned": response.model,
                          "system_fingerprint": getattr(response, "system_fingerprint", None),
                          "finish_reason": response.choices[0].finish_reason,
                          "tokens": {"input": response.usage.prompt_tokens,
                                     "output": response.usage.completion_tokens}})
            event["estimated_cost_usd"] = llm._coste(model, response.usage.prompt_tokens,
                                                     response.usage.completion_tokens)
            write(directory / "llamadas" / f"{event['id']}_respuesta.json",
                  {**event, "content": response.choices[0].message.content})
            if response.model != model:
                raise RuntimeError(f"Modelo devuelto {response.model}, distinto del congelado {model}.")
            return name, response
        except Exception as exc:
            event["error"] = {"type": type(exc).__name__, "message": str(exc)}
            raise
        finally:
            write(directory / "provider_calls.json", events)

    llm._pedir_openai = observed
    try:
        yield
    finally:
        llm._pedir_openai = original
        manifest["provider_calls"] = events


def execute(directory, inputs, manifest):
    brief, person, research = (deepcopy(inputs[k]) for k in ("brief", "persona", "research"))
    # P0 validado; P1/P2 reutilizados deliberadamente. Regenerarlos añadiría variables.
    contracts.brief(brief)
    contracts.research(research)
    contracts.persona(person, brief)
    for name, data in (("brief", brief), ("research", research), ("persona", person),
                       ("estado", {"regeneraciones": 0})):
        write(directory / f"{name}.json", data)
    write(directory / "p2_audiencia.json", person)
    context = p2_persona.inyectar(brief, person)
    with llm.auditar(directory), record_provider(directory, manifest):
        premises = p3_premisas.ejecutar(brief, person, research, context)
        write(directory / "p3_premisas.json", premises)
        write(directory / "premisas.json", premises)
        premise = next(item for item in premises["premisas"] if item["id"] == "A")
        outline = p4_escaleta.ejecutar(brief, premise, context)
        write(directory / "p4_escaleta.json", outline)
        write(directory / "escaleta.json", outline)
        # Reutiliza exactamente la orquestación de Sites: mínimo 3, máximo 5 revisiones.
        for iteration in range(sites_backend.MAX_REVIEWS):
            project = sites_backend._project(directory)
            sites_backend._review_pass(directory, project, premise, context)
            revision = read(directory / "revision.json")
            write(directory / "pasadas" / f"revision_{iteration + 1:02}.json", revision)
            candidate = revision.get("candidato")
            if candidate:
                write(directory / "p5_guion.json", candidate)
                # Exportar el candidato no implica aprobación interna.
                export_pdf.generar(candidate, brief, str(directory / "guion.pdf"))
                export_fdx.guardar(candidate, brief, str(directory / "guion.fdx"))
            write(directory / "p6_verificacion.json", revision["pasadas"][-1])
            if revision.get("aprobado") or revision.get("agotado"):
                break
        if not revision.get("candidato"):
            raise RuntimeError("P6 terminó sin candidato estructurado exportable.")
        ElementTree.fromstring((directory / "guion.fdx").read_bytes())
        assert (directory / "guion.pdf").read_bytes().startswith(b"%PDF")
    return bool(revision.get("aprobado"))


def run(args):
    root = Path(__file__).resolve().parents[1]
    output = Path(args.output).resolve()
    preflight = read(Path(args.preflight))
    if args.live and "models" not in preflight:
        raise RuntimeError("Falta comprobación previa de los snapshots.")
    llm.DRY = not args.live
    llm.MAX_COST = args.budget
    llm.OUTPUT_LIMIT = 6000  # Mismo límite en las cinco condiciones, incluido 90 s.
    for role, alias in (("intermediate", "gpt-4o-mini"), ("writing", "gpt-4o")):
        model = preflight["models"][role]
        llm.PRECIOS[model] = llm.PRECIOS[alias]
    llm.MODEL_MID = preflight["models"]["intermediate"]
    llm.MODEL_WRITE = preflight["models"]["writing"]
    os.environ["STORIDEX_RESEARCH_ENABLED"] = "false"
    if args.live and not llm.hay_llave():
        raise RuntimeError("No hay clave autorizada disponible.")
    inputs = conditions(Path(args.pilot))
    hashes = source_hashes(root)
    if args.live and (len(args.code_commit) != 40 or not args.code_commit.isalnum()):
        raise ValueError("Falta el commit identificable del código.")
    output.mkdir(parents=True, exist_ok=False)  # Nunca sobrescribe una prueba anterior.
    common = {
        "experiment": "OFAT incidencia sobre un caso congelado", "date_utc": now(),
        "mode": "live" if args.live else "dry_NOT_EVIDENCE", "code_commit": args.code_commit,
        "duration_commit": "6f4dca6b7e045ccc634cf5c289113ed00b56707e",
        "source_files_sha256": hashes, "python": platform.python_version(),
        "models": preflight["models"], "grounding": False, "preflight": preflight,
        "budget_per_execution_usd": args.budget, "maximum_five_executions_usd": 5 * args.budget,
        "max_output_tokens": llm.OUTPUT_LIMIT, "seed": None,
        "temperatures": {"P3": 0.9, "P4": 0.4, "P5_initial": 0.65,
                         "P5_correction": 0.35, "P6": 0.0},
        "review_policy": {"minimum": sites_backend.MIN_REVIEWS, "maximum": sites_backend.MAX_REVIEWS},
        "premise_selection": "A por ID, regla determinista anterior a generar",
        "P0_P1_P2": "P0 valida; dossier y audiencia ya producidos se congelan y reutilizan; P3–P6 se ejecutan",
        "baseline_normalization": "Piloto original: 15 s. Base del experimento: 30 s en forma y restricciones.",
        "audience_alternative": "Hipótesis experimental T4; mismos perfil, segmento, consumo y lenguaje; no es evidencia del público",
        "retries": "Sin relanzamiento de ejecuciones. Se conservan el reintento de contrato y el ciclo P6 existentes, con todas sus llamadas.",
        "analysis_rule": "Distancia de edición normalizada de palabras (Levenshtein) en diálogo final; comparar E1/E3–E5 con E1/E2. Descripción exploratoria, no umbral estadístico.",
        "rates_per_million_usd": {key: llm.PRECIOS[key] for key in preflight["models"].values()},
        "cost_scope": "Estimación según tabla de referencia del código y tokens del proveedor; no factura. Excluye infraestructura y grounding previo.",
    }
    write(output / "protocolo_congelado.json", common)
    write(output / "fuentes_piloto" / "brief_original.json", read(Path(args.pilot) / "brief.json"))
    write(output / "fuentes_piloto" / "p2_base.json", inputs["E1"]["persona"])
    write(output / "fuentes_piloto" / "p2_alterno.json", inputs["E3"]["persona"])
    manifests = {}
    for execution, data in inputs.items():
        directory = output / execution
        variable, base_level, alternate_level = LEVELS[execution]
        manifest = {**deepcopy(common), "execution": execution, "variable": variable,
                    "base_level": base_level, "alternate_level": alternate_level,
                    "status": "planned", "input_sha256": {key: digest(value) for key, value in data.items()},
                    "dossier_sha256": digest(data["research"]["dossier_referencias"]),
                    "differences_from_E1": differences(inputs["E1"], data),
                    "coverage": data["persona"]["cobertura"],
                    "estimated_cost_usd": 0.0, "approved_internal": None}
        for name, value in data.items():
            write(directory / "entradas" / f"{name}.json", value)
        write(directory / "entradas" / "dossier.json", data["research"]["dossier_referencias"])
        manifest["input_files_sha256"] = {path.name: sha256(path.read_bytes()).hexdigest()
                                           for path in sorted((directory / "entradas").glob("*.json"))}
        write(directory / "manifest.json", manifest)
        manifests[execution] = manifest
    stopped = False
    for execution, data in inputs.items():
        directory, manifest = output / execution, manifests[execution]
        manifest.update({"status": "running", "started_at_utc": now()})
        write(directory / "manifest.json", manifest)
        print(f"{execution}: inicio ({manifest['variable']})", flush=True)
        try:
            if source_hashes(root) != hashes:
                raise RuntimeError("El código cambió después de congelar el protocolo.")
            manifest["approved_internal"] = execute(directory, data, manifest)
            manifest["status"] = "complete"
        except Exception as exc:
            stopped = True
            error = {"execution": execution, "date_utc": now(), "type": type(exc).__name__,
                     "message": str(exc), "traceback": traceback.format_exc()}
            write(directory / "detencion.json", error)
            errors = read(directory / "errors.json", [])
            write(directory / "errors.json", [*errors, error])
            manifest.update({"status": "stopped", "error": error})
            if not (directory / "p6_verificacion.json").exists():
                write(directory / "p6_verificacion.json", {
                    "diagnostico_detencion": error, "hallazgos": [str(exc)], "aprobado": False})
            print(f"{execution}: DETENCIÓN {error['type']}: {error['message']}", flush=True)
        finally:
            trace = read(directory / "trace.json", {"llamadas": [], "costo_estimado": 0, "tokens": {}})
            manifest["estimated_cost_usd"] = max(trace.get("costo_estimado", 0), round(sum(
                call.get("estimated_cost_usd", 0) for call in manifest.get("provider_calls", [])), 8))
            manifest["tokens"] = trace.get("tokens", {})
            manifest["finished_at_utc"] = now()
            write(directory / "manifest.json", manifest)
            if not (directory / "errors.json").exists():
                write(directory / "errors.json", [])
            if not (directory / "trace.json").exists():
                write(directory / "trace.json", trace)
        print(f"{execution}: {manifest['status']}, aprobación={manifest['approved_internal']}, "
              f"coste={manifest['estimated_cost_usd']:.8f}", flush=True)
        if stopped:
            break
    from tools.incidence_analysis import report
    report(output)
    return 1 if stopped else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", required=True)
    parser.add_argument("--preflight", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--budget", type=float, default=2.0)
    parser.add_argument("--live", action="store_true")
    raise SystemExit(run(parser.parse_args()))
