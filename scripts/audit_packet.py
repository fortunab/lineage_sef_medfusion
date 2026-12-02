"""Audit a captured packet against explicitly mapped local artifact bytes."""
import argparse
import json
from pathlib import Path
from sef_medfusion.audit import audit_json, audit_rdf

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('packet', type=Path)
parser.add_argument('--artifact-map', type=Path, required=True)
parser.add_argument('--method', choices=['L', 'S', 'J', 'R'], default='R')
parser.add_argument('--output', type=Path)
args = parser.parse_args()
packet = json.loads(args.packet.read_text(encoding='utf-8'))
mapping = json.loads(args.artifact_map.read_text(encoding='utf-8'))
for name, entry in packet['artifacts'].items():
    entry['data'] = (args.artifact_map.parent / mapping[name]).read_bytes()
result = (audit_json(packet, args.method == 'J') if args.method in ['L', 'J']
          else audit_rdf(packet, args.method == 'R'))
text = json.dumps(result, indent=2)
if args.output:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text + '\n', encoding='utf-8')
print(text)
# A rejected packet is an audit finding, not a tool execution failure.
