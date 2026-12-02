"""Generate audit manuscript figures/tables from a completed measured run."""
import argparse
from pathlib import Path
from sef_medfusion.audit_report import generate_audit_report

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo-root', type=Path, default=Path('.'))
parser.add_argument('--audit-root', type=Path, default=Path('results/audit'))
args = parser.parse_args()
generate_audit_report(args.repo_root, args.audit_root)
