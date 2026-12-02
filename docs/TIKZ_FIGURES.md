# TikZ figures and data provenance

All figure sources are editable TikZ/PGFPlots. The main paper renders them
inline by default. Cached PDFs are compiled from the same standalone sources.

## Main figures

`audit_architecture.tex` is a native TikZ diagram of observed records,
additional evidence, the four methods, and diagnostic findings.

`audit_costs.tex` uses the actual `scaling.json` measurements. Each dataset
has L/S/J/R curves at 32, 128, 512, and all test observations. The line values
are medians over three repetitions after an untimed warm-up. Tables also
retain the first and third quartiles. Both axes are logarithmic. Source
tables are exported at 17 significant digits.

The supplementary `signals.tex` retains every seed-17 clean and PGD point: 1,000 + 1,000 for
Kather and 861 + 861 for SIPaKMeD. Axes use recorded normalized gradient and
maximum confidence. The boundary comes from the fixed calibration parameters.
These points are vector marks, with no raster layer and no subsampling.

## Regeneration

From the repository root:

```bash
python scripts/report_audit_study.py
python scripts/build_figures.py
```

The first reads the completed measured audit, recomputes counts from raw
case records, and writes the new tables, numeric macros, plot tables, and
TikZ sources. The second discovers the standalone documents in
`paper/figures/standalone/` and compiles their PDFs using an installed
latexmk, pdfLaTeX, or Tectonic. Use `--compiler PATH` to select an executable.

The original `export_tikz.py` command still regenerates the original four
pipeline/ROC/signal/learning source sets from recorded prediction runs.
Those numerical figure sources remain available as supplementary assets.
It does not overwrite the two audit-specific figure sources.

Common colors, axes, and typography are in `figures/tikz-settings.tex`.
Compile standalone wrappers from the `paper/` working directory. The supplied
Python build script handles Tectonic's root-file search-path convention.
Switching `cachedfigures` in `paper/preamble.tex` selects inline sources or
the matching cached PDFs. The primary Overleaf build needs no Python,
external data download, or shell escape.
