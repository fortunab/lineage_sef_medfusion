"""Compare isolation policies on the original, unmodified source manifests."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from rdflib import Graph, Literal, Namespace, RDF
from rdflib.plugins.sparql import prepareQuery

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo-root', type=Path, default=Path('.'))
parser.add_argument('--output', type=Path, default=Path('results/source_policy'))
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
protocol = args.repo_root / 'docs' / 'MANIFEST_POLICY_PROTOCOL.md'
digest = lambda data: hashlib.sha256(data).hexdigest()
config = {'protocol_sha256': digest(protocol.read_bytes()),
          'code_sha256': digest(Path(__file__).read_bytes()),
          'kather_family_regex': r'CRC-Prim-HE-[0-9]+', 'patient_ids_verified': False}
(args.output / 'configuration.json').write_text(json.dumps(config, indent=2) + '\n')
A = Namespace('urn:sef:source-policy:')
query = '''PREFIX p: <urn:sef:source-policy:>
SELECT ?group WHERE {
 ?record a p:Membership; p:group ?group; p:split ?split .
} GROUP BY ?group HAVING (COUNT(DISTINCT ?split) > 1)
'''
prepared = prepareQuery(query)
reports = []
for dataset in ['kather2016', 'sipakmed']:
    path = args.repo_root / 'results' / 'manifests' / (dataset + '.json')
    records = json.loads(path.read_text(encoding='utf-8'))['records']
    policies = ['source_file', 'filename_family' if dataset == 'kather2016' else 'source_cluster']
    for policy in policies:
        counts = defaultdict(Counter)
        graph = Graph()
        graph.bind('p', A)
        unmatched = 0
        for i, record in enumerate(records):
            if policy == 'source_file':
                group = record['file_sha256']
            elif policy == 'source_cluster':
                group = record['group']
            else:
                match = re.search(config['kather_family_regex'], record['id'])
                if match is None:
                    unmatched += 1
                    continue
                group = match.group()
            counts[group][record['split']] += 1
            node = A['record/' + str(i)]
            graph.add((node, RDF.type, A.Membership))
            graph.add((node, A.group, Literal(group)))
            graph.add((node, A['split'], Literal(record['split'])))
        python_overlap = {group for group, splits in counts.items() if len(splits) > 1}
        rdf_overlap = {str(row.group) for row in graph.query(prepared)}
        assert python_overlap == rdf_overlap
        value = {'dataset': dataset, 'policy': policy, 'records': len(records),
                 'matched_records': sum(sum(s.values()) for s in counts.values()),
                 'unmatched_records': unmatched, 'groups': len(counts),
                 'groups_spanning_partitions': len(python_overlap),
                 'overlap_groups': sorted(python_overlap),
                 'python_sparql_agree': True,
                 'source_manifest_sha256': digest(path.read_bytes()),
                 'group_partition_counts': {k: dict(v) for k, v in sorted(counts.items())}}
        reports.append(value)
        print({k: v for k, v in value.items() if k not in ['group_partition_counts', 'overlap_groups']}, flush=True)
        if policy != 'source_file':
            graph.serialize(args.output / (dataset + '_group_policy.ttl'), format='turtle')
(args.output / 'summary.json').write_text(json.dumps(reports, indent=2) + '\n')
(args.output / 'group_policy.rq').write_text(query, encoding='utf-8')
