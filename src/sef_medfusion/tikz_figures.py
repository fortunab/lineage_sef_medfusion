"""Export the recorded study as editable TikZ/PGFPlots figures.

No model inference, sampling, smoothing, or image tracing takes place here.
Every scatter point is retained; ROC coordinates use the original sklearn
calculation. Tables use 17 significant digits to round-trip float64 values.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score, roc_curve

NAMES = {"kather2016": "Kather 2016", "sipakmed": "SIPaKMeD"}
SIGNALS = ["uncertainty", "entropy", "gradient", "combined"]
COLORS = {"uncertainty": "sefOrange", "entropy": "sefPurple",
          "gradient": "sefGreen", "combined": "sefBlue"}

SETTINGS = r"""% Shared by the article and the standalone figure documents.
\usepackage{tikz,pgfplots}
\usetikzlibrary{arrows.meta,positioning}
\usepgfplotslibrary{fillbetween}
\pgfplotsset{compat=1.18}
\definecolor{sefBlue}{HTML}{224D8A}
\definecolor{sefOrange}{HTML}{A8541D}
\definecolor{sefPurple}{HTML}{A05CA6}
\definecolor{sefGreen}{HTML}{24846B}
\definecolor{sefAttack}{HTML}{B54B2C}
\definecolor{sefPale}{HTML}{EDF2F8}
\pgfplotsset{
  sef axis/.style={
    scale only axis, axis lines=left,
    font=\fontsize{8}{9.4}\selectfont,
    title style={font=\fontsize{9.4}{11}\selectfont},
    label style={font=\fontsize{8}{9.4}\selectfont},
    tick label style={font=\fontsize{7.5}{9}\selectfont},
    axis line style={black!65,line width=0.35pt},
    tick style={black!65,line width=0.35pt},
    tick align=outside, grid=major,
    grid style={black!10,line width=0.25pt},
    legend style={font=\fontsize{6.6}{7.8}\selectfont,
      draw=black!25,fill=white,fill opacity=0.9,text opacity=1,
      at={(0.98,0.02)},anchor=south east,
      inner sep=1.5pt,row sep=-1pt},
    legend cell align=left,
    clip=true,
  },
  sef unit axis/.style={sef axis,xmin=0,xmax=1.02,ymin=0,ymax=1.02,
    xtick={0,0.2,0.4,0.6,0.8,1},ytick={0,0.2,0.4,0.6,0.8,1}},
}
"""

ARCHITECTURE = r"""% Editable native TikZ diagram; no external graphics.
\begin{tikzpicture}[x=1cm,y=1cm,
  stage/.style={draw=sefBlue,fill=sefPale,line width=0.6pt,
    rounded corners=2pt,align=center,inner sep=2pt,
    minimum height=1.65cm,font=\fontsize{7.2}{8.8}\selectfont},
  flow/.style={-{Stealth[length=3pt,width=3pt]},line width=0.65pt}]
\node[stage,text width=2.05cm] (images) at (1.2,2.7)
  {Public images\\fixed splits\\source hashes};
\node[stage,text width=2.45cm] (models) at (4.0,2.7)
  {Compact CNN pool\\train-only proxy\\classification};
\node[stage,text width=2.45cm] (monitor) at (7.0,2.7)
  {Gradient +\\confidence score\\review flags};
\node[stage,text width=3.15cm] (graph) at (10.4,2.7)
  {RDF / PROV-O\\SHACL validation\\events + monitor};
\draw[flow] (images.east) -- (models.west);
\draw[flow] (models.east) -- (monitor.west);
\draw[flow] (monitor.east) -- (graph.west);
\node[align=center,text=black!65,font=\fontsize{7.5}{9}\selectfont]
  at (6.1,0.9) {External TNM records retain their source.\\
    Image classes do not determine a TNM stage.};
\pgfresetboundingbox
\path[use as bounding box] (0,0) rectangle (12.2,4.5096);
\end{tikzpicture}
"""


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _table(path, headers, values):
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError(f"Invalid plotting coordinates: {path}")
    np.savetxt(path, values, fmt="%.17g", header=" ".join(headers), comments="")


def _axis(index, height, extras):
    x = 1.15 if index == 0 else 7.25
    return ("\\begin{axis}[sef unit axis,anchor=south west,"
            f"at={{({x}cm,1.05cm)}},width=4.7cm,height={height}cm,\n  {extras}]\n")


def _finish(parts, height, titles, axis_height):
    # Place titles after all axes. This also keeps them independent of the
    # layer configuration used for the learning-curve fill-between bands.
    for index, title in enumerate(titles):
        x = 3.5 if index == 0 else 9.6
        parts.append("\\node[anchor=south,font=\\fontsize{9.4}{11}\\selectfont] "
                     f"at ({x},{1.30 + axis_height:.4f}) {{{title}}};\n")
    parts += ["\\pgfresetboundingbox\n",
              f"\\path[use as bounding box] (0,0) rectangle (12.2,{height});\n",
              "\\end{tikzpicture}\n"]
    return "".join(parts)


def generate_tikz_figures(config, results_root, figures):
    """Write all plot tables, TikZ sources, wrappers, and a provenance manifest.

    Compile the article directly to render TikZ. For standalone cached PDFs,
    run scripts/build_figures.py after this function, or after editing TikZ.
    """
    root, figures = Path(results_root), Path(figures)
    data = figures / "data"
    standalone = figures / "standalone"
    data.mkdir(parents=True, exist_ok=True)
    standalone.mkdir(parents=True, exist_ok=True)
    if len(config["datasets"]) != 2:
        raise ValueError("The paper layout expects the two declared study datasets.")
    seed = config["seeds"][0]
    manifest = {"format": "TikZ/PGFPlots", "seed": seed,
                "scatter_subsampled": False, "roc_smoothed": False,
                "float_format": "17 significant digits", "datasets": {}}
    roc = ["% Generated from recorded probabilities; legend values are AUROC.\n",
           "\\begin{tikzpicture}[x=1cm,y=1cm]\n"]
    scatter = ["% Every recorded clean/PGD point is included.\n",
               "\\begin{tikzpicture}[x=1cm,y=1cm]\n"]
    learning = ["% Mean and sample SD across the declared initialization seeds.\n",
                "\\begin{tikzpicture}[x=1cm,y=1cm]\n"]
    for index, dataset in enumerate(config["datasets"]):
        folder = root / dataset / f"seed_{seed}"
        paths = {name: folder / f"{name}_signals.npz" for name in ["clean", "pgd20_08"]}
        with np.load(paths["clean"], allow_pickle=False) as clean, np.load(
                paths["pgd20_08"], allow_pickle=False) as attack:
            records = {"clean": {key: clean[key] for key in clean.files},
                       "pgd20_08": {key: attack[key] for key in attack.files}}
        clean, attack = records["clean"], records["pgd20_08"]
        labels = np.r_[np.zeros(len(clean["labels"])), np.ones(len(attack["labels"]))]
        item = {"input_sha256": {name: _hash(path) for name, path in paths.items()},
                "clean_points": len(clean["labels"]), "pgd_points": len(attack["labels"]),
                "roc": {}, "learning": {}}

        roc.append(_axis(index, 4.15,
                         "xlabel={False-positive rate},ylabel={True-positive rate}"))
        for name in SIGNALS:
            scores = np.r_[clean["score_" + name], attack["score_" + name]]
            fpr, tpr, _ = roc_curve(labels, scores)
            auroc = float(roc_auc_score(labels, scores))
            filename = f"{dataset}_roc_{name}.dat"
            _table(data / filename, ["fpr", "tpr"], np.c_[fpr, tpr])
            item["roc"][name] = {"coordinates": len(fpr), "auroc": auroc,
                                  "table_sha256": _hash(data / filename)}
            roc += [f"\\addplot[{COLORS[name]},line width=0.8pt,no marks] "
                    f"table[x=fpr,y=tpr] {{figures/data/{filename}}};\n",
                    f"\\addlegendentry{{{name} ({auroc:.2f})}}\n"]
        roc += ["\\addplot[black!50,densely dotted,line width=0.5pt,forget plot] "
                "coordinates {(0,0) (1,1)};\n", "\\end{axis}\n"]

        scatter.append(_axis(index, 3.55,
                             "xlabel={Calibrated gradient (clipped)},ylabel={Maximum confidence}"))
        for name, label, color, mark in [
                ("clean", "Clean", "sefBlue", "*"),
                ("pgd20_08", "PGD 8/255", "sefAttack", "x")]:
            z = records[name]
            filename = f"{dataset}_{name}_scatter.dat"
            _table(data / filename, ["gradient", "confidence"],
                   np.c_[z["score_gradient"], z["confidence"]])
            item.setdefault("scatter_tables", {})[name] = _hash(data / filename)
            scatter += [f"\\addplot[only marks,{color},mark={mark},mark size=0.65pt,"
                        "opacity=0.24,mark options={line width=0.35pt}] "
                        f"table[x=gradient,y=confidence] {{figures/data/{filename}}};\n",
                        f"\\addlegendentry{{{label}}}\n"]
        calibration = _read(folder / "calibration.json")
        alpha = calibration["alpha"]
        slope = alpha / (1 - alpha)
        intercept = 1 - calibration["thresholds"]["combined"] / (1 - alpha)
        item["flag_boundary"] = {"slope": slope, "intercept": intercept,
                                  "calibration_sha256": _hash(folder / "calibration.json")}
        scatter += ["\\addplot[black!80,dashed,line width=0.6pt] coordinates "
                    f"{{(0,{intercept:.17g}) (1,{intercept + slope:.17g})}};\n",
                    "\\addlegendentry{Flag boundary}\n", "\\end{axis}\n"]

        x = 1.15 if index == 0 else 7.25
        learning += ["\\begin{axis}[sef axis,anchor=south west,"
                     f"at={{({x}cm,1.05cm)}},width=4.7cm,height=3.55cm,"
                     "xlabel={Epoch},"
                     "ylabel={Tuning macro F1 (\\%)},xmin=1,xmax=25,"
                     "xtick={1,5,10,15,20,25}]\n"]
        for wi, width in enumerate(config["widths"]):
            run_paths = [root / dataset / f"seed_{s}" / f"width_{width}.json"
                         for s in config["seeds"]]
            runs = [_read(path) for path in run_paths]
            values = np.array([[row["tune_macro_f1"] for row in run["history"]]
                               for run in runs]) * 100
            epochs = np.arange(1, values.shape[1] + 1)
            mean, sd = values.mean(0), values.std(0, ddof=1)
            filename = f"{dataset}_learning_width_{width}.dat"
            _table(data / filename, ["epoch", "mean", "lower", "upper"],
                   np.c_[epochs, mean, mean - sd, mean + sd])
            item["learning"][str(width)] = {
                "epochs": len(epochs), "table_sha256": _hash(data / filename),
                "input_sha256": [_hash(path) for path in run_paths]}
            color = ["sefBlue", "sefOrange", "sefGreen"][wi]
            key = f"d{index}w{width}"
            learning += [f"\\addplot[draw=none,name path={key}upper,forget plot] "
                         f"table[x=epoch,y=upper] {{figures/data/{filename}}};\n",
                         f"\\addplot[draw=none,name path={key}lower,forget plot] "
                         f"table[x=epoch,y=lower] {{figures/data/{filename}}};\n",
                         f"\\addplot[fill={color},fill opacity=0.13,draw=none,forget plot] "
                         f"fill between[of={key}upper and {key}lower];\n",
                         f"\\addplot[{color},line width=0.8pt,no marks] "
                         f"table[x=epoch,y=mean] {{figures/data/{filename}}};\n",
                         f"\\addlegendentry{{width {width}}}\n"]
        learning.append("\\end{axis}\n")
        manifest["datasets"][dataset] = item

    titles = [NAMES[dataset] for dataset in config["datasets"]]
    sources = {"architecture": ARCHITECTURE,
               "roc": _finish(roc, 6.1642, titles, 4.15),
               "signals": _finish(scatter, 5.5560, titles, 3.55),
               "learning": _finish(learning, 5.5560, titles, 3.55)}
    (figures / "tikz-settings.tex").write_text(SETTINGS, encoding="utf-8")
    for name, source in sources.items():
        (figures / f"{name}.tex").write_text(source, encoding="utf-8")
        wrapper = ("% Compile from the paper/ directory; see scripts/build_figures.py.\n"
                   "\\documentclass[tikz,border=0pt]{standalone}\n"
                   "\\usepackage[T1]{fontenc}\n"
                   "\\input{figures/tikz-settings}\n\\begin{document}\n"
                   f"\\input{{figures/{name}}}\n\\end{{document}}\n")
        (standalone / f"{name}.tex").write_text(wrapper, encoding="utf-8")
    (figures / "plot_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
