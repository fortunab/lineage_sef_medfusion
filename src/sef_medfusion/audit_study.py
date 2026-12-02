"""Controlled audit incidents on the recorded histology/cytology predictions."""
from __future__ import annotations

from copy import deepcopy
import io
import json
import os
from pathlib import Path
import platform
import sys
import time

import numpy as np
import pyshacl
import rdflib

from .audit import (audit_json, audit_rdf, json_bytes, key, metadata, sha256,
                    to_graph, SHAPES, QUERIES)

FAMILIES = ["missing_model", "confidence_range", "duplicate_event", "lost_event",
            "stale_model", "stale_calibration", "source_rebinding", "input_rebinding",
            "class_payload", "score_rule", "flag_rule", "checkpoint_bytes",
            "calibration_bytes", "split_overlap", "coherent_rewrite"]
METHODS = {"L": lambda p: audit_json(p, False),
           "S": lambda p: audit_rdf(p, False),
           "J": lambda p: audit_json(p, True),
           "R": lambda p: audit_rdf(p, True)}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def context(repo, dataset, seed):
    folder = repo / "results" / dataset / f"seed_{seed}"
    manifest_path = repo / "results" / "manifests" / f"{dataset}.json"
    manifest = read(manifest_path)
    test = [r for r in manifest["records"] if r["split"] == "test"]
    model_path = repo / "checkpoints" / dataset / f"seed_{seed}" / "width_8.pt"
    paths = {"checkpoint": model_path, "calibration": folder / "calibration.json",
             "manifest": manifest_path, "configuration": repo / "results" / "config.json",
             "clean_signals": folder / "clean_signals.npz",
             "pgd_signals": folder / "pgd20_08_signals.npz"}
    artifacts = {name: {"data": path.read_bytes()} for name, path in paths.items()}
    for item in artifacts.values():
        item["sha256"] = sha256(item["data"])
    assert artifacts["checkpoint"]["sha256"] == read(folder / "width_8.json")["checkpoint_sha256"]
    calibration = read(paths["calibration"])
    recorded_events = [json.loads(line) for line in
                       (repo / "results" / dataset / "seed_17" / "events.jsonl").read_text().splitlines()]
    clean_hashes = {r["id"]: r["input_sha256"] for r in recorded_events if r["condition"] == "clean"}
    recorded_by_key = {(r["id"], r["condition"]): r for r in recorded_events}
    model_hash = artifacts["checkpoint"]["sha256"]
    run_id = f"{dataset}-{seed}-{model_hash[:12]}"
    contract = {"run_id": run_id, "dataset": dataset, "seed": seed,
                "model_sha256": model_hash,
                "calibration_sha256": artifacts["calibration"]["sha256"],
                "gradient_scale": calibration["gradient_scale"],
                "alpha": calibration["alpha"], "threshold": calibration["thresholds"]["combined"],
                "check_groups": dataset == "sipakmed"}
    by_id = {}
    for name, condition in [("clean_signals", "clean"), ("pgd_signals", "pgd20_eps8")]:
        with np.load(io.BytesIO(artifacts[name]["data"]), allow_pickle=False) as z:
            if name == "pgd_signals":
                assert np.array_equal(z["indices"], np.arange(len(test)))
            assert len(z["labels"]) == len(test)
            for i, source in enumerate(test):
                score = float(z["score_combined"][i])
                event = {"id": source["id"], "condition": condition, "run_id": run_id,
                         "dataset": dataset, "seed": seed,
                         "model_sha256": model_hash,
                         "calibration_sha256": contract["calibration_sha256"],
                         "source_file_sha256": source["file_sha256"],
                         "input_sha256": clean_hashes[source["id"]] if name == "clean_signals"
                         else str(z["input_sha256"][i]),
                         "predicted_class": manifest["classes"][int(z["probabilities"][i].argmax())],
                         "confidence": float(z["confidence"][i]),
                         "gradient_norm": float(z["gradient"][i]),
                         "score": score, "flagged": score > contract["threshold"]}
                if seed == 17:
                    original = recorded_by_key[(source["id"], condition)]
                    for field in ["source_file_sha256", "input_sha256", "model_sha256",
                                  "predicted_class", "confidence", "gradient_norm", "score", "flagged"]:
                        assert event[field] == original[field], (dataset, source["id"], field)
                ref = deepcopy(event)
                ref.update({"evidence_sha256": artifacts[name]["sha256"],
                            "evidence_artifact": name, "evidence_row": i})
                by_id[(source["id"], condition)] = (event, ref)
    memberships = [{"source_file_sha256": r["file_sha256"], "group": r["group"], "split": r["split"]}
                   for r in manifest["records"]]
    return {"by_id": by_id, "test_ids": [r["id"] for r in test],
            "memberships": memberships, "contract": contract, "artifacts": artifacts,
            "classes": manifest["classes"], "artifact_paths": paths}


def packet(ctx, ids):
    pairs = [ctx["by_id"][(identifier, condition)] for identifier in ids
             for condition in ["clean", "pgd20_eps8"]]
    return {"events": [deepcopy(p[0]) for p in pairs],
            "reference": [deepcopy(p[1]) for p in pairs],
            "memberships": deepcopy(ctx["memberships"]),
            "contract": deepcopy(ctx["contract"]), "artifacts": deepcopy(ctx["artifacts"])}


def mutate(base, family, alternative, classes):
    p = deepcopy(base)
    event = next(e for e in p["events"] if e["condition"] == "clean" and not e["flagged"])
    target = key(event)
    details = {"family": family, "target": target}
    if family == "missing_model":
        del event["model_sha256"]
    elif family == "confidence_range":
        event["confidence"] = 1.25
    elif family == "duplicate_event":
        p["events"].append(deepcopy(event))
    elif family == "lost_event":
        p["events"].remove(event)
    elif family == "stale_model":
        event["model_sha256"] = alternative["contract"]["model_sha256"]
    elif family == "stale_calibration":
        event["calibration_sha256"] = alternative["contract"]["calibration_sha256"]
    elif family == "source_rebinding":
        event["source_file_sha256"] = next(e["source_file_sha256"] for e in p["events"]
                                          if e["id"] != event["id"])
    elif family == "input_rebinding":
        event["input_sha256"] = sha256(("unrelated-input:" + target).encode())
    elif family in ["class_payload", "coherent_rewrite"]:
        new_class = classes[(classes.index(event["predicted_class"]) + 1) % len(classes)]
        event["predicted_class"] = new_class
        if family == "coherent_rewrite":
            ref = next(r for r in p["reference"] if key(r) == target)
            artifact = ref["evidence_artifact"]
            old_digest = p["artifacts"][artifact]["sha256"]
            with np.load(io.BytesIO(p["artifacts"][artifact]["data"]), allow_pickle=False) as archive:
                values = {k: archive[k].copy() for k in archive.files}
            row = values["probabilities"][ref["evidence_row"]]
            old_argmax = int(row.argmax())
            new_argmax = classes.index(new_class)
            row[old_argmax], row[new_argmax] = row[new_argmax], row[old_argmax]
            out = io.BytesIO()
            np.savez_compressed(out, **values)
            data = out.getvalue()
            digest = sha256(data)
            p["artifacts"][artifact] = {"data": data, "sha256": digest}
            ref["predicted_class"] = new_class
            for reference in p["reference"]:
                if reference["evidence_sha256"] == old_digest:
                    reference["evidence_sha256"] = digest
            details["rewritten_evidence"] = artifact
    elif family == "score_rule":
        event["score"] += 0.2 if event["score"] < 0.7 else -0.2
    elif family == "flag_rule":
        event["flagged"] = not event["flagged"]
    elif family == "checkpoint_bytes":
        item = p["artifacts"]["checkpoint"]
        changed = bytearray(item["data"])
        changed[-1] ^= 1
        item["data"] = bytes(changed)
        details["target"] = "checkpoint"
    elif family == "calibration_bytes":
        item = p["artifacts"]["calibration"]
        value = json.loads(item["data"])
        value["thresholds"]["combined"] += 0.01
        item["data"] = json.dumps(value, sort_keys=True).encode()
        details["target"] = "calibration"
    elif family == "split_overlap":
        membership = next(m for m in p["memberships"]
                          if m["source_file_sha256"] == event["source_file_sha256"])
        p["memberships"].append({**membership, "split": "train"})
        details["target"] = event["source_file_sha256"]
    else:
        raise ValueError(family)
    details["packet_metadata_sha256"] = sha256(json_bytes(p))
    return p, details


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def run_study(repo, output, pilot=False, skip_scaling=False):
    repo, output = Path(repo), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    protocol = repo / "docs" / "AUDIT_PROTOCOL.md"
    config = {"protocol_sha256": sha256(protocol.read_bytes()), "selection_seed": 20261202,
              "batches_per_dataset": 1 if pilot else 10, "images_per_batch": 16,
              "fault_families": FAMILIES, "pilot": pilot,
              "code_sha256": {name: sha256((repo / "src" / "sef_medfusion" / name).read_bytes())
                              for name in ["audit.py", "audit_study.py"]}}
    _write(output / "configuration.json", config)
    _write(output / "environment.json", {"python": sys.version, "platform": platform.platform(),
                                        "processor": platform.processor(), "numpy": np.__version__,
                                        "rdflib": rdflib.__version__, "pyshacl": pyshacl.__version__})
    query_dir = repo / "src" / "sef_medfusion" / "resources" / "audit_queries"
    query_dir.mkdir(parents=True, exist_ok=True)
    for name, source in QUERIES.items():
        (query_dir / (name + ".rq")).write_text(source, encoding="utf-8")
    SHAPES.serialize(repo / "src" / "sef_medfusion" / "resources" / "audit_shapes.ttl", format="turtle")
    cases, scaling = [], []
    random = np.random.default_rng(config["selection_seed"])
    raw_path = output / "cases.jsonl"
    with raw_path.open("w", encoding="utf-8") as raw:
        for dataset in ["kather2016", "sipakmed"]:
            print('Loading actual recorded evidence:', dataset, flush=True)
            ctx = context(repo, dataset, 17)
            alternative = context(repo, dataset, 29)
            assert ctx["test_ids"] == alternative["test_ids"]
            indices = random.permutation(len(ctx["test_ids"]))[:config["batches_per_dataset"] * 16]
            for trial, chunk in enumerate(indices.reshape(-1, 16)):
                ids = [ctx["test_ids"][int(i)] for i in chunk]
                base = packet(ctx, ids)
                for family in ["valid_seed17", "valid_seed29"] + FAMILIES:
                    if family.startswith("valid_"):
                        data = base if family == "valid_seed17" else packet(alternative, ids)
                        detail = {"family": family, "target": None,
                                  "packet_metadata_sha256": sha256(json_bytes(data))}
                    else:
                        data, detail = mutate(base, family, alternative, ctx["classes"])
                    row = {"dataset": dataset, "trial": trial, "image_ids": ids,
                           "mutation": detail, "methods": {}}
                    order = list(METHODS)
                    shift = len(cases) % len(order)
                    for method in order[shift:] + order[:shift]:
                        function = METHODS[method]
                        result = function(data)
                        result["target_localized"] = detail["target"] is not None and any(
                            issue["target"] == detail["target"] for issue in result["issues"])
                        row["methods"][method] = result
                    # Check equivalence of the two independently implemented
                    # full contracts, not agreement with a desired reject rate.
                    assert row["methods"]["J"]["rejected"] == row["methods"]["R"]["rejected"], row
                    cases.append(row)
                    raw.write(json.dumps(row) + "\n")
                    raw.flush()
                    if trial == 0 and family in ["lost_event", "stale_calibration", "coherent_rewrite"]:
                        example_dir = output / "examples" / dataset / family
                        _write(example_dir / "packet_metadata.json", metadata(data, True))
                        _write(example_dir / "report.json", row)
                        to_graph(data, True).serialize(example_dir / "packet.ttl", format="turtle")
                        artifact_map = {}
                        for artifact, item in data["artifacts"].items():
                            original_path = ctx["artifact_paths"][artifact]
                            if item["data"] != base["artifacts"][artifact]["data"]:
                                original_path = example_dir / 'artifacts' / (artifact + original_path.suffix)
                                original_path.parent.mkdir(parents=True, exist_ok=True)
                                original_path.write_bytes(item["data"])
                            artifact_map[artifact] = Path(os.path.relpath(original_path.resolve(), example_dir.resolve())).as_posix()
                        _write(example_dir / 'artifact-map.json', artifact_map)
                print(dataset, 'batch', trial + 1, '/', config['batches_per_dataset'],
                      'complete;', len(cases), 'packets', flush=True)
            if not skip_scaling:
                for count in [32, 128, 512, len(ctx["test_ids"]) * 2]:
                    sample = packet(ctx, ctx["test_ids"][:count // 2])
                    for method, function in METHODS.items():
                        function(sample)  # explicit untimed warm-up
                        measurements = []
                        for repeat in range(3):
                            result = (audit_rdf(sample, method == "R", serialize=True)
                                      if method in ["S", "R"] else function(sample))
                            assert not result["rejected"], (dataset, count, method, result['issues'][:3])
                            measurements.append(result)
                        scaling.append({"dataset": dataset, "records": count,
                                        "method": method, "measurements": measurements})
                        _write(output / "scaling.json", scaling)
                    print(dataset, 'scaling', count, 'records complete', flush=True)
    summary = {"pilot": pilot, "packets": len(cases), "families": {}, "controls": {},
               "datasets": {}, "full_contracts_agree": True}
    for family in ["valid_seed17", "valid_seed29"] + FAMILIES:
        subset = [row for row in cases if row["mutation"]["family"] == family]
        summary["families"][family] = {"packets": len(subset), "methods": {
            method: {"rejected": sum(row["methods"][method]["rejected"] for row in subset),
                     "localized": sum(row["methods"][method]["target_localized"] for row in subset),
                     "median_ms": float(np.median([row["methods"][method]["total_seconds"] for row in subset]) * 1000)}
            for method in METHODS}}
    for dataset in ["kather2016", "sipakmed"]:
        subset = [row for row in cases if row["dataset"] == dataset]
        summary["datasets"][dataset] = {method: {
            "control_false_alarms": sum(row["methods"][method]["rejected"] for row in subset
                                         if row["mutation"]["family"].startswith("valid_")),
            "changed_packets_rejected": sum(row["methods"][method]["rejected"] for row in subset
                                             if row["mutation"]["family"] in FAMILIES)} for method in METHODS}
    _write(output / "summary.json", summary)
    print(json.dumps(summary['datasets'], indent=2), flush=True)
    return summary
