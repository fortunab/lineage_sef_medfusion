# Prediction audit: evidence and interpretation

The audit packet is an observed export plus a reference capture ledger, run
bindings, source memberships, and artifact digests/bytes. Read the protocol
in `AUDIT_PROTOCOL.md` before interpreting the benchmark's rejection counts.

## The four methods

L receives the observed records and checks fields, numeric bounds, digest
syntax, and key uniqueness. S expresses the corresponding checks with RDF,
SHACL, and an aggregate key query. Both can accept a packet whose existing
records look valid even though an expected observation was lost.

J and R additionally receive the same capture ledger, run bindings, source
memberships, and checkpoint/calibration/configuration/manifest/signal bytes.
J uses Python joins; R uses SPARQL with key-indexed reference IRIs. Neither
uses the benchmark ground-truth labels. Shapes and queries are prepared once
before timings. The shared byte check uses SHA-256.

The exported record key is `(run_id, source_id, condition)`. A clean and a
PGD image retain the source ID but have distinct conditions and processed
input hashes. RDF observations have separate occurrence nodes, so duplicate
JSONL rows remain observable instead of collapsing into one RDF subject.
Reference IRIs are derived deterministically from the key. Required records
are checked against this reference set, rather than inferred from the number
of flagged observations.

## Findings and example packets

Each finding has a rule code, a target key or artifact, and where applicable
a field. The `examples` folder contains three replayable incident types:

1. **lost_event:** removes an unflagged event. The flag count stays the same;
   key coverage reports the missing prediction.
2. **stale_calibration:** substitutes another initialization seed's valid
   calibration digest in one observation. The required run binding differs.
3. **coherent_rewrite:** permutes an output probability vector, updates the
   class and reference ledger, writes a new NPZ copy, and updates its digest.
   The packet remains internally consistent and is accepted.

`packet_metadata.json` contains the records and declared metadata.
`artifact-map.json` maps artifact names to paths relative to that map file.
Unmodified artifacts refer back to the delivered result/checkpoint files;
rewritten evidence is stored alongside the example. This is portable after
extracting the full repository. `packet.ttl` is the RDF view. `report.json`
retains all four methods' findings and the injected target.

From the repository root:

```bash
python scripts/audit_packet.py results/audit/examples/sipakmed/stale_calibration/packet_metadata.json --artifact-map results/audit/examples/sipakmed/stale_calibration/artifact-map.json --method J
python scripts/audit_packet.py results/audit/examples/sipakmed/stale_calibration/packet_metadata.json --artifact-map results/audit/examples/sipakmed/stale_calibration/artifact-map.json --method R
```

The methods return findings after a completed audit; a rejected packet is
not itself a command execution error. Missing files and unreadable packet
formats are tool errors and should be corrected before interpreting results.

## What is verified

- Record types, bounds, and digest syntax.
- Expected-key coverage, uniqueness, and consistency of run bindings.
- Agreement with captured source/input/class values.
- Score recomputation within 2e-6 and the strict review threshold rule.
- Contradictory source split assertions; group assertions for SIPaKMeD.
- Supplied artifact bytes against their declared digests.

The input hash check compares captured identities. Original processed-image
tensors are not bundled, so their pixel bytes are not independently replayed
by the audit. The original source images are also not redistributed.

The capture ledger is a retained assertion by the pipeline, not a trusted
external observer. The auditor does not prove execution of preprocessing or
the neural network. A writer can change evidence and its matching digest.
There is no digital signature, append-only trusted store, or independently
anchored root. The coherent-rewrite case is included to expose this limit.
An accepted packet can also contain a faithfully recorded wrong prediction.

## Byte fidelity in Git

The recorded digests identify exact bytes, including line endings in JSON
and protocol files. The repository's `.gitattributes` disables automatic
line-ending conversion so a Windows/Unix checkout preserves those measured
files. Source diffs remain textual. Editing or reserializing an artifact
creates a new byte identity and requires updated capture metadata. See
[Git's text-attribute documentation](https://git-scm.com/docs/gitattributes).

## Measurements

`cases.jsonl` records every changed/control packet and its selected source
IDs. Timing includes representation construction plus audit with the same
packet already loaded. JSON encodes/parses its representation; RDF constructs
a graph. J/R include byte hashing. Image preparation, model inference, and
disk reads are outside that measured interval. Turtle serialization and
serialized metadata sizes are retained separately in scaling measurements.

The contract coverage is intentionally tested using known intervention
families. It is not a population-wide real-incident detector evaluation.
Timing is local to these implementations and this CPU process. Reusing an
immutable context or using a persistent graph store could change the costs.
