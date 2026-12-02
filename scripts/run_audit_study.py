"""Run the lineage fault-injection benchmark on delivered experimental evidence."""
import argparse
from pathlib import Path
from sef_medfusion.audit_study import run_study

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo-root', type=Path, default=Path('.'))
parser.add_argument('--output', type=Path, default=Path('results/audit'))
parser.add_argument('--pilot', action='store_true')
parser.add_argument('--skip-scaling', action='store_true')
args = parser.parse_args()
if (args.output / 'cases.jsonl').exists():
    parser.error('Output already contains a run; select a fresh --output directory.')
run_study(args.repo_root, args.output, args.pilot, args.skip_scaling)
