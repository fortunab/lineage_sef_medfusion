# SeF-MedFusion: prediction-lineage audit

This artifact accompanies **Auditing Prediction Lineage in Histology and
Cytology**. It compares field-level validation with cross-record and artifact
checks on recorded Kather 2016 and SIPaKMeD predictions. JSON and RDF contract
implementations receive the same evidence. The paper reports their measured
coverage and cost, including a coherent evidence rewrite that internal
consistency checks cannot authenticate.

The previous classification and gradient-confidence monitoring implementation
is retained, together with all trained reference checkpoints and recorded
experiments. Its adversarial detection results are weak. Audit acceptance
means agreement with captured evidence; it does not validate a diagnosis,
establish robust classification, or authenticate the capture writer.

## Install

Use Python 3.12 and the versions in `requirements-tested.txt` for the recorded
environment. From the repository root:

```bash
python -m venv .venv
# PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Reproduce the audit without retraining

The delivered predictions, manifests, calibrations, and checkpoints are
sufficient. No source-image download or new neural inference is needed.
Choose a fresh output directory to retain the original measured run:

```bash
python scripts/run_audit_study.py --output results/audit_repeat
python scripts/audit_source_manifests.py
python scripts/report_audit_study.py --audit-root results/audit_repeat
python scripts/verify_audit_study.py --audit-root results/audit_repeat
```

The benchmark uses ten disjoint batches of 16 source images per dataset,
with a clean and PGD record per image. It runs 15 single-incident changes per
batch, plus valid seed-17 and seed-29 controls. The exact design, trust
assumptions, method definitions, timing scope, and selection seed are in
[the audit protocol](docs/AUDIT_PROTOCOL.md). Source and protocol hashes are
saved before execution. Local timings will vary across machines.

The separate manifest audit compares source-file, source-cluster, and
inferred filename-family isolation policies on the original records. It
reports exact group sets and partition counts using Python and SPARQL.
See `docs/MANIFEST_POLICY_PROTOCOL.md`; filename families are not verified
patient identifiers. Its results are in `results/source_policy/`.

Methods are:

- **L:** JSONL fields, types, ranges, digest syntax, and duplicate keys.
- **S:** equivalent RDF schema checks using SHACL and key uniqueness.
- **J:** JSON contract with capture-ledger joins, run bindings, expected-key
  coverage, score/flag rules, split assertions, and artifact-byte checks.
- **R:** RDF implementation of the same contract, using native SPARQL queries.

The JSON and RDF joins are separate implementations. Reference IRIs are
derived from keys, allowing indexed lookups rather than a Cartesian product
of observation and reference classes. Both full methods use SHA-256 for
the supplied artifact bytes. No external signatures or model-replay witness
is supplied. See [the audit guide](docs/PREDICTION_AUDIT.md).

## Inspect and replay individual findings

The measured run is in `results/audit/`:

- `configuration.json`: protocol/code hashes and fixed design.
- `cases.jsonl`: every intervention/control, selected image IDs, diagnostics,
  target localization, packet metadata digest, and timings.
- `summary.json`: per-family counts and dataset summaries.
- `scaling.json`: all three timed repetitions at each export size.
- `analysis.json`: independently recomputed counts, plot values, and the
  retrospective error count among accepted valid predictions.
- `examples/`: lost-event, stale-calibration, and coherent-rewrite packets,
  RDF exports, reports, and portable maps to the required artifact files.

For example, compare local and full checks of a lost event:

```bash
python scripts/audit_packet.py results/audit/examples/kather2016/lost_event/packet_metadata.json --artifact-map results/audit/examples/kather2016/lost_event/artifact-map.json --method L
python scripts/audit_packet.py results/audit/examples/kather2016/lost_event/packet_metadata.json --artifact-map results/audit/examples/kather2016/lost_event/artifact-map.json --method R
```

Findings identify a key or artifact and the violated rule. An audit rejection
is a reported finding; the command exits normally after a completed audit.
The reusable implementation is `src/sef_medfusion/audit.py`; the workload and
mutations are in `audit_study.py`. Native queries and SHACL shapes are in
`src/sef_medfusion/resources/audit_queries/` and `audit_shapes.ttl`.

## Build or edit the paper

All article components are in `paper/sections/`. The abstract, introduction,
related work, methods, experimental protocol, results, discussion,
conclusions, acknowledgments, and bibliography setup are separate files.

Upload the Overleaf archive or the contents of `paper/`. Choose pdfLaTeX and
select `main.tex` for LLNCS or `main_aina.tex` for the AINA `svproc` variant.
Class and bibliography-style files retain their original contents.

All figures have editable TikZ/PGFPlots sources and supplied data tables.
Inline TikZ is the default. Cached vector PDFs are compiled from the same
sources; `\cachedfigurestrue` in `preamble.tex` enables that alternative.
The supplementary original signal/ROC/learning plots remain available as sources.

```bash
python scripts/build_figures.py
python scripts/build_paper.py
```

The first command requires an installed TeX compiler and refreshes the cached
PDFs. It is optional for inline Overleaf compilation. See `paper/README.md`
and `docs/TIKZ_FIGURES.md` for source layout and figure provenance. The paper
build script checks the inclusive 12-page limit.

## Original prediction experiments

To repeat the underlying classification and perturbation experiments, use
the original pipeline:

```bash
python scripts/reproduce.py
```

This downloads provider data, prepares partitions, trains the candidate
pool, evaluates attacks, reruns the original secondary analyses, generates
the original numerical tables/figure sources, and verifies outputs. It can
take substantial time and requires about 5.44 GB of source archives plus
extraction space. Data stay in the Git-ignored `data/` directory. Run the
audit study separately afterward to regenerate the revised paper's audit
tables. Existing finished outputs are verified before training resumes.

The new article uses the width-8 checkpoints as fixed workloads. The old
three-width proxy audit, FedAvg simulation, and external-TNM preservation
code remain available for the original reconstruction; they are outside
the revised paper's evaluated contribution. The historical design and its
limitations are in `docs/PROTOCOL.md` and `docs/RECONSTRUCTION_AUDIT.md`.

Original verification artifacts remain in `results/verification.json`,
`results/attack_replay_check.json`, and each dataset's
`seed_17/reproduction_check.json`.
All reference model files are in `checkpoints/`. Arrays can be loaded with
`numpy.load(path, allow_pickle=False)`; source images are not redistributed.

## Data attribution and rights

Kather 2016: [Zenodo, DOI 10.5281/zenodo.53169](https://zenodo.org/records/53169),
CC BY 4.0; cite Kather et al., *Multi-class texture analysis in colorectal
cancer histology*, Scientific Reports 6, 27988 (2016).

SIPaKMeD: [original University of Ioannina release](https://www.cse.uoi.gr/~marina/sipakmed.html).
The provider permits experimental use with citation to Plissiti et al.,
ICIP 2018, pp. 3144-3148, DOI 10.1109/ICIP.2018.8451588. No additional
dataset license is granted here.

Code is MIT licensed. Manuscript rights belong to its authors. Springer
templates and third-party data retain their respective notices and terms.
This package does not create a remote repository or submit a paper.
