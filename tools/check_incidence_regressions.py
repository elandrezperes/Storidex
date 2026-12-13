"""Revisión documental posterior sobre copias: no regenera E1–E5 ni llama APIs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from core import llm
from core.phases import p6_qa


def main(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    if output == source or source in output.parents:
        raise ValueError("La revisión posterior debe guardarse fuera del experimento histórico.")
    output.mkdir(parents=True, exist_ok=False)
    llm.DRY = True
    summary = []
    for execution in ("E1", "E2", "E3", "E4", "E5"):
        directory = source / execution
        names = {"brief": "entradas/brief.json", "persona": "p2_audiencia.json",
                 "guion": "p5_guion.json", "escaleta": "p4_escaleta.json"}
        # Deserializar crea copias independientes en memoria; solo output es escribible.
        data = {name: json.loads((directory / path).read_text()) for name, path in names.items()}
        before = {path: sha256((directory / path).read_bytes()).hexdigest() for path in names.values()}
        review = p6_qa.revisar_brief(data["brief"], data["persona"], data["guion"], data["escaleta"])
        assert all(sha256((directory / path).read_bytes()).hexdigest() == digest for path, digest in before.items())
        record = {"execution_origin": execution, "kind": "post_experiment_offline_regression",
                  "new_generation": False, "model_calls": 0, "source_sha256": before,
                  "review_under_corrected_code": review}
        (output / f"{execution}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
        summary.append({"origin": execution, "would_pass_corrected_checks": not review["hallazgos"],
                        "trace_ok": review["trazabilidad"]["ok"], "tone_ok": review["tono"]["ok"],
                        "duration_ok": review["duracion"]["dentro_de_rango"],
                        "findings": review["hallazgos"]})
    (output / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    main(args.source, args.output)
