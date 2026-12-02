# Auditing Prediction Lineage in Histology and Cytology

Upload this folder's contents to Overleaf, select pdfLaTeX, and choose:

- `main.tex`: Springer LLNCS variant.
- `main_aina.tex`: AINA `svproc` variant.

Both use the same scientific text. All content is modular:

```text
sections/
  frontmatter.tex
  abstract.tex
  introduction.tex
  related_work.tex
  methods.tex
  experimental_protocol.tex
  results.tex
  discussion.tex
  conclusions.tex
  acknowledgments.tex
  references.tex
```

`main.tex` contains only the ordered inputs and document environment.
Packages, figure settings, and numeric macros are loaded in `preamble.tex`.
The unmodified Springer class/style files and `references.bib` are included.

## Figures and numerical tables

The main article uses these editable native sources:

- `figures/audit_architecture.tex`: shared evidence and the four audit methods.
- `figures/audit_costs.tex`: measured scaling costs from the audit experiment.

Their coordinate tables are in `figures/data/`; retain that folder in
Overleaf. Figures are rendered directly from TikZ/PGFPlots by default.
Cached figure PDFs were compiled from the same sources. Set
`\cachedfigurestrue` in `preamble.tex` to use them after rebuilding the
PDFs for any edited sources. No shell escape is required.

The old signal, ROC, learning, and original pipeline figure sources are retained as
supplementary implementation assets; they are not inserted in this article.
The plotting style is shared through `figures/tikz-settings.tex`.

Tables and numbers are already in `generated/`. The audit-specific files
are generated from measured `results/audit/` outputs in the implementation
package. Neither Python, raw datasets, nor model checkpoints are needed to
compile this Overleaf project.

From the full implementation repository root:

```bash
python scripts/report_audit_study.py
python scripts/build_figures.py
python scripts/build_paper.py
```

Use a fresh output directory with `run_audit_study.py` to repeat the audit;
see the repository README and `docs/AUDIT_PROTOCOL.md`. Local execution
times vary by hardware. The paper build checks a maximum of 12 pages
including references; inspect the PDF after substantive edits.
