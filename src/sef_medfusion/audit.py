"""Prediction-lineage audit with JSON and RDF implementations of one contract.

These checks establish consistency with captured evidence. They do not prove
that a writer ran a model, authenticate a packet, or validate a diagnosis.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
import re
import time

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF, URIRef, XSD
from rdflib.plugins.sparql import prepareQuery

A = Namespace("urn:sef:audit:")
PROV = Namespace("http://www.w3.org/ns/prov#")
TEXT = ["id", "condition", "run_id", "dataset", "predicted_class"]
HASHES = ["model_sha256", "calibration_sha256", "source_file_sha256", "input_sha256"]
NUMBERS = {"confidence": (0, 1), "gradient_norm": (0, None), "score": (0, 1)}
BINDINGS = ["run_id", "dataset", "seed", "model_sha256", "calibration_sha256"]
EVIDENCE = {"source_file_sha256": "source_binding", "input_sha256": "input_binding",
            "predicted_class": "class_payload"}
TOLERANCE = 2e-6
PREFIX = "PREFIX a: <urn:sef:audit:>\n"

QUERIES = {
    "duplicate_key": PREFIX + """
SELECT ?key WHERE { ?o a a:Observation; a:key ?key }
GROUP BY ?key HAVING (COUNT(?o) > 1)
""",
    "missing_event": PREFIX + """
SELECT ?key WHERE {
 ?r a a:Reference; a:key ?key .
 FILTER NOT EXISTS { ?o a:reference ?r }
}
""",
    "unexpected_event": PREFIX + """
SELECT ?key WHERE {
 ?o a a:Observation; a:key ?key; a:reference ?r .
 FILTER NOT EXISTS { ?r a a:Reference }
}
""",
    "bindings": PREFIX + """
SELECT ?key ?field WHERE {
 VALUES ?field { a:run_id a:dataset a:seed a:model_sha256 a:calibration_sha256 }
 ?o a a:Observation; a:key ?key; ?field ?actual .
 a:contract ?field ?expected . FILTER (?actual != ?expected)
}
""",
    "evidence": PREFIX + """
SELECT ?key ?field WHERE {
 {
  ?o a a:Observation; a:key ?key; a:source_file_sha256 ?actual .
  BIND(IRI(CONCAT("urn:sef:audit:reference/", SHA256(STR(?key)))) AS ?r)
  ?r a:source_file_sha256 ?expected . FILTER (?actual != ?expected)
  BIND(a:source_file_sha256 AS ?field)
 } UNION {
  ?o a a:Observation; a:key ?key; a:input_sha256 ?actual .
  BIND(IRI(CONCAT("urn:sef:audit:reference/", SHA256(STR(?key)))) AS ?r)
  ?r a:input_sha256 ?expected . FILTER (?actual != ?expected)
  BIND(a:input_sha256 AS ?field)
 } UNION {
  ?o a a:Observation; a:key ?key; a:predicted_class ?actual .
  BIND(IRI(CONCAT("urn:sef:audit:reference/", SHA256(STR(?key)))) AS ?r)
  ?r a:predicted_class ?expected . FILTER (?actual != ?expected)
  BIND(a:predicted_class AS ?field)
 }
}
""",
    "score_rule": PREFIX + """
SELECT ?key WHERE {
 ?o a a:Observation; a:key ?key; a:gradient_norm ?g; a:confidence ?c; a:score ?s .
 a:contract a:gradient_scale ?scale; a:alpha ?alpha .
 BIND(IF(?g / ?scale < 1, ?g / ?scale, 1) AS ?ng)
 BIND(?alpha * ?ng + (1 - ?alpha) * (1 - ?c) AS ?expected)
 FILTER (ABS(?s - ?expected) > 0.000002)
}
""",
    "flag_rule": PREFIX + """
SELECT ?key WHERE {
 ?o a a:Observation; a:key ?key; a:score ?s; a:flagged ?flag .
 a:contract a:threshold ?threshold . FILTER (?flag != (?s > ?threshold))
}
""",
    "split_overlap": PREFIX + """
SELECT ?source WHERE {
 ?m a a:Membership; a:source_file_sha256 ?source; a:split ?split .
} GROUP BY ?source HAVING (COUNT(DISTINCT ?split) > 1)
""",
    "group_overlap": PREFIX + """
SELECT ?group WHERE {
 a:contract a:check_groups true .
 ?m a a:Membership; a:group ?group; a:split ?split .
} GROUP BY ?group HAVING (COUNT(DISTINCT ?split) > 1)
""",
}
PREPARED = {name: prepareQuery(query) for name, query in QUERIES.items()}


def key(event):
    return "|".join(str(event.get(field, "<missing>")) for field in ["run_id", "id", "condition"])


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def metadata(packet, full):
    value = {"events": packet["events"]}
    if full:
        value.update({name: packet[name] for name in ["contract", "reference", "memberships"]})
        value["artifacts"] = {name: {"sha256": item["sha256"], "bytes": len(item["data"])}
                              for name, item in packet["artifacts"].items()}
    return value


def json_bytes(packet, full=True):
    return json.dumps(metadata(packet, full), separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("utf-8")


def _issue(code, target, field=None):
    value = {"code": code, "target": str(target)}
    if field is not None:
        value["field"] = str(field)
    return value


def _local_json(events):
    issues = []
    for event in events:
        for field in TEXT + HASHES + list(NUMBERS) + ["seed", "flagged"]:
            value = event.get(field)
            valid = field in event
            if field in TEXT:
                valid &= isinstance(value, str) and bool(value)
            elif field in HASHES:
                valid &= isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{64}", value or ""))
            elif field in NUMBERS:
                lo, hi = NUMBERS[field]
                valid &= type(value) in [int, float]
                if valid:
                    valid &= math.isfinite(value) and value >= lo and (hi is None or value <= hi)
            elif field == "seed":
                valid &= type(value) is int
            else:
                valid &= type(value) is bool
            if not valid:
                issues.append(_issue("schema", key(event), field))
    issues += [_issue("duplicate_key", k) for k, count in Counter(map(key, events)).items() if count > 1]
    return issues


def _artifact_issues(packet):
    issues = []
    for name, item in packet["artifacts"].items():
        if sha256(item["data"]) != item["sha256"]:
            issues.append(_issue("artifact_bytes", name))
    for artifact, field in [("checkpoint", "model_sha256"), ("calibration", "calibration_sha256")]:
        if packet["contract"][field] != packet["artifacts"][artifact]["sha256"]:
            issues.append(_issue("artifact_binding", artifact, field))
    return issues


def audit_json(packet, full=False):
    start = time.perf_counter()
    encoded = json_bytes(packet, full)
    view = json.loads(encoded)
    represented = time.perf_counter()
    issues = _local_json(view["events"])
    if full:
        contract = view["contract"]
        refs = {key(row): row for row in view["reference"]}
        observed = {key(row) for row in view["events"]}
        issues += [_issue("missing_event", k) for k in refs.keys() - observed]
        issues += [_issue("unexpected_event", k) for k in observed - refs.keys()]
        for event in view["events"]:
            k = key(event)
            for field in BINDINGS:
                if field in event and event[field] != contract[field]:
                    issues.append(_issue("run_binding", k, field))
            if k in refs:
                for field, code in EVIDENCE.items():
                    if field in event and event[field] != refs[k][field]:
                        issues.append(_issue(code, k, field))
            if all(type(event.get(f)) in [int, float] for f in ["gradient_norm", "confidence", "score"]):
                expected = (contract["alpha"] * min(event["gradient_norm"] / contract["gradient_scale"], 1)
                            + (1 - contract["alpha"]) * (1 - event["confidence"]))
                if abs(expected - event["score"]) > TOLERANCE:
                    issues.append(_issue("score_rule", k))
                if event.get("flagged") != (event["score"] > contract["threshold"]):
                    issues.append(_issue("flag_rule", k))
        sources, groups = defaultdict(set), defaultdict(set)
        for row in view["memberships"]:
            sources[row["source_file_sha256"]].add(row["split"])
            groups[row["group"]].add(row["split"])
        issues += [_issue("split_overlap", k) for k, splits in sources.items() if len(splits) > 1]
        if contract["check_groups"]:
            issues += [_issue("group_overlap", k) for k, splits in groups.items() if len(splits) > 1]
        hash_start = time.perf_counter()
        issues += _artifact_issues(packet)
        hash_seconds = time.perf_counter() - hash_start
    else:
        hash_seconds = 0.0
    end = time.perf_counter()
    return {"rejected": bool(issues), "issues": issues, "metadata_bytes": len(encoded),
            "representation_seconds": represented - start,
            "audit_seconds": end - represented, "hash_seconds": hash_seconds,
            "total_seconds": end - start}


def to_graph(packet, full=False):
    graph = Graph()
    graph.bind("a", A)
    graph.bind("prov", PROV)

    def fields(node, values):
        for field, value in values.items():
            if value is None:
                continue
            if field in NUMBERS and type(value) in [int, float]:
                value, dtype = float(value), XSD.double
            else:
                dtype = XSD.boolean if type(value) is bool else (
                    XSD.integer if type(value) is int else XSD.double if type(value) is float else XSD.string)
            graph.add((node, A[field], Literal(value, datatype=dtype)))

    for index, event in enumerate(packet["events"]):
        node = A[f"observation/{index}"]
        graph.add((node, RDF.type, A.Observation))
        fields(node, {name: event[name] for name in TEXT + HASHES + list(NUMBERS) + ["seed", "flagged"]
                      if name in event})
        graph.add((node, A.key, Literal(key(event), datatype=XSD.string)))
        if full:
            reference = A['reference/' + sha256(key(event).encode('utf-8'))]
            graph.add((node, A.reference, reference))
        run = URIRef("urn:sef:run:" + str(event.get("run_id", "missing")))
        graph.add((node, PROV.wasGeneratedBy, run))
        graph.add((run, RDF.type, PROV.Activity))
        if event.get("input_sha256"):
            source = URIRef("urn:sha256:" + event["input_sha256"])
            graph.add((node, PROV.wasDerivedFrom, source))
            graph.add((source, RDF.type, PROV.Entity))
        if event.get("model_sha256"):
            graph.add((run, PROV.used, URIRef("urn:sha256:" + event["model_sha256"])))
    if full:
        fields(A.contract, packet["contract"])
        for index, row in enumerate(packet["reference"]):
            node = A['reference/' + sha256(key(row).encode('utf-8'))]
            graph.add((node, RDF.type, A.Reference))
            fields(node, {name: row[name] for name in EVIDENCE})
            graph.add((node, A.key, Literal(key(row), datatype=XSD.string)))
            if row.get("evidence_sha256"):
                graph.add((node, PROV.wasDerivedFrom, URIRef("urn:sha256:" + row["evidence_sha256"])))
        for index, row in enumerate(packet["memberships"]):
            node = A[f"membership/{index}"]
            graph.add((node, RDF.type, A.Membership))
            fields(node, row)
        for name, item in packet["artifacts"].items():
            node = URIRef("urn:sha256:" + item["sha256"])
            graph.add((node, RDF.type, PROV.Entity))
            graph.add((node, A.artifactName, Literal(name, datatype=XSD.string)))
            graph.add((A.contract, PROV.used, node))
    return graph


def shape_graph():
    graph = Graph()
    SH = Namespace("http://www.w3.org/ns/shacl#")
    shape = A.ObservationShape
    graph.add((shape, RDF.type, SH.NodeShape))
    graph.add((shape, SH.targetClass, A.Observation))
    from rdflib import BNode
    for field in TEXT + HASHES + list(NUMBERS) + ["seed", "flagged"]:
        rule = BNode()
        graph.add((shape, SH.property, rule))
        graph.add((rule, SH.path, A[field]))
        graph.add((rule, SH.minCount, Literal(1)))
        graph.add((rule, SH.maxCount, Literal(1)))
        dtype = XSD.double if field in NUMBERS else (XSD.integer if field == "seed" else
                  XSD.boolean if field == "flagged" else XSD.string)
        graph.add((rule, SH.datatype, dtype))
        if field in TEXT:
            graph.add((rule, SH.minLength, Literal(1)))
        if field in HASHES:
            graph.add((rule, SH.pattern, Literal("^[a-f0-9]{64}$")))
        if field in NUMBERS:
            lo, hi = NUMBERS[field]
            graph.add((rule, SH.minInclusive, Literal(lo)))
            if hi is not None:
                graph.add((rule, SH.maxInclusive, Literal(hi)))
    return graph


SHAPES = shape_graph()


def audit_rdf(packet, full=False, serialize=False):
    start = time.perf_counter()
    graph = to_graph(packet, full)
    represented = time.perf_counter()
    _, report, _ = validate(graph, shacl_graph=SHAPES, inference="none")
    SH = Namespace("http://www.w3.org/ns/shacl#")
    issues = []
    for result in report.subjects(RDF.type, SH.ValidationResult):
        focus = report.value(result, SH.focusNode)
        path = report.value(result, SH.resultPath)
        issues.append(_issue("schema", graph.value(focus, A.key) or focus,
                             str(path).removeprefix(str(A))))
    for event in packet["events"]:
        for field in NUMBERS:
            value = event.get(field)
            if type(value) in [int, float] and not math.isfinite(value):
                issues.append(_issue("schema", key(event), field))
    issues += [_issue("duplicate_key", row.key) for row in graph.query(PREPARED["duplicate_key"])]
    if full:
        for code in ["missing_event", "unexpected_event", "score_rule", "flag_rule"]:
            issues += [_issue(code, row.key) for row in graph.query(PREPARED[code])]
        for row in graph.query(PREPARED["bindings"]):
            issues.append(_issue("run_binding", row.key, str(row.field).removeprefix(str(A))))
        for row in graph.query(PREPARED["evidence"]):
            field = str(row.field).removeprefix(str(A))
            issues.append(_issue(EVIDENCE[field], row.key, field))
        for row in graph.query(PREPARED["split_overlap"]):
            issues.append(_issue("split_overlap", row.source))
        for row in graph.query(PREPARED["group_overlap"]):
            issues.append(_issue("group_overlap", row.group))
        hash_start = time.perf_counter()
        issues += _artifact_issues(packet)
        hash_seconds = time.perf_counter() - hash_start
    else:
        hash_seconds = 0.0
    end = time.perf_counter()
    stats = {"rejected": bool(issues), "issues": issues, "triples": len(graph),
             "representation_seconds": represented - start,
             "audit_seconds": end - represented, "hash_seconds": hash_seconds,
             "total_seconds": end - start}
    if serialize:
        serialization_start = time.perf_counter()
        turtle = graph.serialize(format="turtle", encoding="utf-8")
        stats.update({"metadata_bytes": len(turtle),
                      "serialization_seconds": time.perf_counter() - serialization_start})
    return stats
