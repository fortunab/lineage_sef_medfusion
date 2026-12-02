# Secondary audit of unmodified source manifests

Specified before computing this analysis on 2 December 2026. This is separate
from the timed fault-injection benchmark; it changes none of that run's rules,
cases, or recorded protocol hash.

Question: do original source-membership records satisfy isolation policies
at different grouping granularities?

For both datasets, check source-file digest reuse across the four partitions.
For SIPaKMeD, also use the existing class-qualified source-cluster identifiers.
For Kather, extract filename families with `CRC-Prim-HE-[0-9]+`; report the
number of unmatched records. These filename families are inferred identifiers,
not independently verified patients. The primary Kather split promises only
tile-level separation, so family overlap is a policy sensitivity result,
not evidence that the implementation violated its declared primary split.

Two implementations consume the same original manifest: a Python aggregation
and a SPARQL GROUP BY / COUNT(DISTINCT split) query. Compare the exact group
sets spanning partitions, retain every group/partition count, and report
group totals and overlap counts. Do not retrain models or claim a causal
generalization effect. No timing comparison is made in this secondary audit.
