"""Recompute audit counts and replay the recorded mutations and example reports."""
import argparse
from collections import Counter
import json
from pathlib import Path

from sef_medfusion.audit import audit_json, audit_rdf, json_bytes, sha256
from sef_medfusion.audit_study import FAMILIES, METHODS, context, mutate, packet

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo-root', type=Path, default=Path('.'))
parser.add_argument('--audit-root', type=Path, default=Path('results/audit'))
args = parser.parse_args()
repo, root = args.repo_root, args.audit_root
config = json.loads((root / 'configuration.json').read_text(encoding='utf-8'))
summary = json.loads((root / 'summary.json').read_text(encoding='utf-8'))
assert not config['pilot'] and not summary['pilot']
assert sha256((repo / 'docs' / 'AUDIT_PROTOCOL.md').read_bytes()) == config['protocol_sha256']
for name, digest in config['code_sha256'].items():
    assert sha256((repo / 'src' / 'sef_medfusion' / name).read_bytes()) == digest, name
cases = [json.loads(line) for line in (root / 'cases.jsonl').read_text(encoding='utf-8').splitlines()]
assert len(cases) == summary['packets'] == 340
assert Counter(row['mutation']['family'] for row in cases) == Counter(
    {name: 20 for name in ['valid_seed17', 'valid_seed29'] + FAMILIES})
for family, stored in summary['families'].items():
    for method in METHODS:
        assert stored['methods'][method]['rejected'] == sum(
            row['methods'][method]['rejected'] for row in cases if row['mutation']['family'] == family)
assert all(row['methods']['J']['rejected'] == row['methods']['R']['rejected'] for row in cases)
for dataset in ['kather2016', 'sipakmed']:
    captures = {seed: context(repo, dataset, seed) for seed in [17, 29]}
    subset = [row for row in cases if row['dataset'] == dataset]
    batches = {row['trial']: tuple(row['image_ids']) for row in subset}
    assert len(batches) == 10 and all(len(set(ids)) == 16 for ids in batches.values())
    all_ids = [identifier for ids in batches.values() for identifier in ids]
    assert len(set(all_ids)) == len(all_ids) == 160
    for row in subset:
        family = row['mutation']['family']
        if family.startswith('valid_'):
            seed = 29 if family == 'valid_seed29' else 17
            data = packet(captures[seed], row['image_ids'])
            digest = sha256(json_bytes(data))
        else:
            base = packet(captures[17], row['image_ids'])
            data, replay = mutate(base, family, captures[29], captures[17]['classes'])
            digest = replay['packet_metadata_sha256']
            assert replay['target'] == row['mutation']['target']
        assert digest == row['mutation']['packet_metadata_sha256'], (dataset, row['trial'], family)
    print(dataset, '170 packet metadata digests reproduced exactly', flush=True)

def diagnostics(result):
    return sorted((issue['code'], issue['target'], issue.get('field', '')) for issue in result['issues'])

examples = []
for metadata_path in sorted((root / 'examples').glob('*/*/packet_metadata.json')):
    folder = metadata_path.parent
    data = json.loads(metadata_path.read_text(encoding='utf-8'))
    mapping = json.loads((folder / 'artifact-map.json').read_text(encoding='utf-8'))
    for name, item in data['artifacts'].items():
        item['data'] = (folder / mapping[name]).read_bytes()
    expected = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
    for method, function in [('J', audit_json), ('R', audit_rdf)]:
        actual = function(data, True)
        assert actual['rejected'] == expected['methods'][method]['rejected']
        assert diagnostics(actual) == diagnostics(expected['methods'][method]), (folder, method)
    examples.append(folder.relative_to(root).as_posix())
    print('Example diagnostics reproduced:', examples[-1], flush=True)
assert len(examples) == 6
scaling = json.loads((root / 'scaling.json').read_text(encoding='utf-8'))
assert len(scaling) == 32
for row in scaling:
    assert len(row['measurements']) == 3
    for measurement in row['measurements']:
        assert not measurement['rejected']
        assert abs(measurement['total_seconds'] - measurement['representation_seconds']
                   - measurement['audit_seconds']) < 1e-8
report = {'packets_reconstructed': 340, 'metadata_digests_exact': True,
          'raw_counts_match_summary': True, 'full_contracts_agree': True,
          'protocol_and_executed_code_hashes_match': True,
          'example_reports_replayed': examples, 'scaling_measurements': 96}
(root / 'independent_verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
