# Prediction-lineage audit protocol

Protocol specified before the fault-injection runs on 2 December 2026.

## Question and scope

Which inconsistencies in exported image predictions require cross-record
lineage or artifact checks, and does an RDF implementation identify more of
them than JSON checks supplied with the same evidence?

The audit concerns record consistency and artifact identity. It does not
decide whether a cell/tissue classification is medically correct. The
existing weak gradient-confidence detector is retained as a case study.
Architecture search, federated learning, and TNM staging are outside the
revised paper's evaluated contribution; their original code is retained.

## Existing evidence

Use the delivered Kather 2016 and SIPaKMeD partitions, width-8 checkpoints,
clean/PGD-20 (8/255) signal arrays, seed-17 JSONL export, calibration files,
and source manifests. No models are retrained. For seed 29, valid replacement
captures use that seed's actual checkpoint, calibration, and signal arrays.
Clean processed-input identities are taken from the seed-17 capture because
preprocessing and the test partition are fixed. PGD identities come from the
attack arrays. The identities were previously checked by minibatch replay.

An audit packet contains observed records, a reference capture ledger derived
from the recorded signal arrays, source/split assertions, run bindings, and
the bytes/digests of the checkpoint, calibration, configuration, source
manifest, and signal artifacts. Reference-ledger values are evidence captured
by the pipeline, not an independently authenticated account of its execution.

## Methods (same observed records)

- **L: JSONL local:** required fields, types, finite numeric ranges, digest
  syntax, and duplicate prediction-key checks. No external lineage or bytes.
- **S: RDF schema:** equivalent SHACL field/type/range checks plus a duplicate
  key query. No cross-artifact contract or byte verification.
- **J: JSON contract:** L plus joins to the capture ledger and run bindings,
  score/flag recomputation, expected-key coverage, split assertions, and
  SHA-256 verification against the supplied bytes.
- **R: RDF contract:** S plus the same contract, evaluated with SPARQL joins
  and arithmetic and SHA-256 byte verification. The JSON and RDF relational
  checks are implemented separately. Both use the same SHA-256 primitive.

SPARQL queries and SHACL shapes are prepared once before packet timing;
Python functions are likewise imported before measurement.
RDF observations point to reference IRIs deterministically derived from the
prediction key. Queries follow that indexed edge rather than taking a
Cartesian product of observation and reference classes. This mirrors the
keyed dictionary join in the JSON implementation. Numeric JSON integers in
real-valued fields are normalized to RDF doubles.

R and J have exactly the same evidence and obligations. More metadata is not
treated as an advantage of RDF itself. Dataset/seed checks and joins are
explicit; there is no OWL inference or claim of implementing all PROV
Constraints. A score residual tolerance of 2e-6 accommodates recorded float32
rounding. Flags use strict score > clean-calibration threshold.

## Units and controls

Use ten disjoint batches of 16 source images per dataset. Each batch contains
both the clean and PGD record of each image: 32 observed records. Source-image
selection uses NumPy seed 20261202. These are export batches, not independent
clinical cohorts. All comparisons use the same batches and injected changes.

Forty valid controls comprise the 20 seed-17 batches and 20 corresponding
seed-29 batches with correctly updated checkpoint/calibration/run bindings.

## Single-incident injections

One changed item per batch, independently for each family; original artifacts
are never modified. The first 14 families describe inconsistencies:

1. Missing model digest.
2. Confidence outside [0,1].
3. Duplicate prediction key.
4. Loss of an unflagged event (so flag counts alone need not change).
5. A well-formed checkpoint digest from another initialization seed.
6. A well-formed calibration digest from another seed.
7. Rebinding a source image to another valid source digest.
8. Replacing the processed-input digest with a valid but unrelated digest.
9. A class label inconsistent with the captured probability argmax.
10. A bounded score inconsistent with the declared confidence/gradient rule.
11. A review flag inconsistent with score > threshold.
12. Checkpoint bytes modified while retaining the declared digest.
13. Calibration bytes modified while retaining the declared digest.
14. Contradictory train/test assertions for a source image.

The 15th family is a boundary control: coherently rewrite an output label,
its captured probability evidence, and all affected references/digests. No
external signature or trusted writer is available. Internal consistency
checks are not expected to distinguish this from a genuine capture. It is
reported alongside the detectable cases, not silently discarded.

This gives 300 changed packets (15 families x 10 batches x 2 datasets) and 40
valid controls. Report per-family rejection counts, not a population-wide
real-incident detection estimate. The rules and cases are deliberately
related; this experiment tests contract coverage and its limits.

## Costs and diagnostic evidence

For every method, time representation construction plus audit with the same
packet already loaded in memory. JSON materializes a JSON representation;
RDF builds its graph. Byte reading from disk, model inference, and original
image preparation are excluded. Byte hashing is included for J/R. Report
median and interquartile range. Separate cost of RDF graph construction and
validation/query work is retained in the raw results.
Method order is rotated by packet ordinal; each method receives a fresh
representation of the same packet.

Measure valid packet sizes 32, 128, 512, and the full test export for each
dataset, with three repeats per method after one warm-up. Keep construction,
validation, query, hash, and serialization measurements explicit. These are
local CPU measurements, not clinical throughput or distributed latency.

Persist every changed packet's mutation description, target key/artifact,
diagnostic codes, timings, evidence hashes, and the exact protocol hash.
Retain representative incident reports and native SPARQL queries. Do not
redistribute the source images. No manuscript result is filled in before the
experiments finish.
