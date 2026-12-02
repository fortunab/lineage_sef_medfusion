"""Regenerate editable TikZ figures from the delivered results, without training."""

import argparse
import json
from pathlib import Path

from sef_medfusion.tikz_figures import generate_tikz_figures

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--results-root', type=Path, default=Path('results'))
parser.add_argument('--paper-root', type=Path, default=Path('paper'))
args = parser.parse_args()
config = json.loads((args.results_root / 'config.json').read_text(encoding='utf-8'))
manifest = generate_tikz_figures(config, args.results_root, args.paper_root / 'figures')
print('Exported four TikZ figures, exact plotting tables, and plot_manifest.json.')
for dataset, record in manifest['datasets'].items():
    print(dataset, record['clean_points'], 'clean and', record['pgd_points'], 'PGD points')
