"""Generate the revised paper's tables, macros and TikZ from measured audits."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from .audit_study import FAMILIES, METHODS
from .report import latex_table

NAMES = {'kather2016': 'Kather 2016', 'sipakmed': 'SIPaKMeD'}
LABELS = ['Missing model digest', 'Confidence outside range', 'Duplicate prediction key',
          'Lost unflagged event', 'Checkpoint from another seed', 'Calibration from another seed',
          'Source image rebound', 'Processed input rebound', 'Class / capture mismatch',
          'Inconsistent score', 'Inconsistent review flag', 'Altered checkpoint bytes',
          'Altered calibration bytes', 'Contradictory split assertions', 'Coherent evidence rewrite']

ARCHITECTURE = r'''% Native TikZ; the contract comparison uses identical evidence.
\begin{tikzpicture}[x=1cm,y=1cm,
 box/.style={draw=sefBlue,fill=sefPale,rounded corners=2pt,
   align=center,minimum height=1.0cm,inner sep=3pt,
   font=\fontsize{8}{9.5}\selectfont},
 flow/.style={-{Stealth[length=3pt,width=3pt]},line width=0.65pt}]
\node[box,text width=3.8cm] (records) at (2.3,3.4)
 {Observed predictions\\keys, labels, scores, flags};
\node[box,text width=6.0cm] (evidence) at (8.4,3.4)
 {Capture ledger and run bindings\\source memberships and artifact bytes};
\node[box,text width=3.8cm] (local) at (2.3,1.45)
 {L: JSONL local\\S: RDF schema};
\node[box,text width=6.0cm] (full) at (8.4,1.45)
 {J: JSON contract\\R: RDF contract};
\draw[flow] (records.south) -- (local.north);
\draw[flow] (records.south east) -- (full.north west);
\draw[flow] (evidence.south) -- (full.north);
\node[font=\fontsize{7.5}{9}\selectfont,align=center] (finding) at (6.1,0.2)
 {Finding: affected prediction key or artifact, and violated rule};
\draw[flow] (local.south) -- (4.8,0.55);
\draw[flow] (full.south) -- (7.4,0.55);
\pgfresetboundingbox
\path[use as bounding box] (0,-0.05) rectangle (12.2,4.35);
\end{tikzpicture}
'''


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _quartiles(values):
    values = np.asarray(values, dtype=float)
    return [float(v) for v in np.quantile(values, [0.25, 0.5, 0.75])]


def generate_audit_report(repo, audit_root):
    repo, audit_root = Path(repo), Path(audit_root)
    summary = _read(audit_root / 'summary.json')
    if summary['pilot']:
        raise ValueError('Pilot runs are not manuscript evidence.')
    cases = [json.loads(line) for line in (audit_root / 'cases.jsonl').read_text(encoding='utf-8').splitlines()]
    scaling = _read(audit_root / 'scaling.json')
    assert len(cases) == 340 and len(scaling) == 32
    paper = repo / 'paper'
    generated, figures = paper / 'generated', paper / 'figures'
    generated.mkdir(exist_ok=True)
    (figures / 'data').mkdir(exist_ok=True)
    counts = {}
    rows = []
    for family, label in [('valid_seed17', 'Valid capture, seed 17'),
                          ('valid_seed29', 'Valid replacement run, seed 29')] + list(zip(FAMILIES, LABELS)):
        subset = [r for r in cases if r['mutation']['family'] == family]
        assert len(subset) == 20
        count = {m: sum(r['methods'][m]['rejected'] for r in subset) for m in METHODS}
        assert count == {m: summary['families'][family]['methods'][m]['rejected'] for m in METHODS}
        counts[family] = count
        rows.append([label, *[str(count[m]) for m in METHODS]])
    assert all(r['methods']['J']['rejected'] == r['methods']['R']['rejected'] for r in cases)
    latex_table(generated / 'audit_coverage_table.tex',
                'Rejected packets out of 20 for each intervention or control. '
                'Each intervention is applied separately to ten batches per dataset. '
                'L/S use local records; J/R receive the same additional evidence. '
                'The coherent rewrite retains internal consistency.',
                'tab:audit-coverage', 'lrrrr', ['Intervention or control', 'L', 'S', 'J', 'R'], rows)

    # Independently count classification errors in accepted valid packets.
    wrong, total = 0, 0
    correctness = {}
    for dataset in NAMES:
        manifest = _read(repo / 'results' / 'manifests' / (dataset + '.json'))
        test = [r for r in manifest['records'] if r['split'] == 'test']
        index = {r['id']: i for i, r in enumerate(test)}
        for seed in [17, 29]:
            folder = repo / 'results' / dataset / f'seed_{seed}'
            by_condition = {}
            for name in ['clean', 'pgd20_08']:
                with np.load(folder / f'{name}_signals.npz', allow_pickle=False) as z:
                    assert np.array_equal(z['labels'], [r['label'] for r in test])
                    if name == 'clean':
                        with np.load(folder / 'width_8_predictions.npz', allow_pickle=False) as pred:
                            assert pred['ids'].tolist() == [r['id'] for r in test]
                            assert np.array_equal(pred['probabilities'], z['probabilities'])
                    by_condition[name] = z['probabilities'].argmax(1) != z['labels']
            subset = [r for r in cases if r['dataset'] == dataset
                      and r['mutation']['family'] == f'valid_seed{seed}'
                      and not r['methods']['J']['rejected'] and not r['methods']['R']['rejected']]
            values = {name: sum(int(by_condition[name][index[i]]) for r in subset for i in r['image_ids'])
                      for name in by_condition}
            correctness[f'{dataset}/seed_{seed}'] = {'errors': values,
                                                   'predictions': sum(len(r['image_ids']) * 2 for r in subset)}
            wrong += sum(values.values())
            total += correctness[f'{dataset}/seed_{seed}']['predictions']
    changed = [r for r in cases if r['mutation']['family'] in FAMILIES]
    control = [r for r in cases if r['mutation']['family'].startswith('valid_')]
    numbers = {
        'AuditChanged': len(changed), 'AuditControls': len(control), 'AuditTotalPackets': len(cases),
        'AuditLocalRejected': sum(r['methods']['L']['rejected'] for r in changed),
        'AuditFullRejected': sum(r['methods']['R']['rejected'] for r in changed),
        'AuditBlindCases': sum(r['mutation']['family'] == 'coherent_rewrite' for r in changed),
        'AuditLocalized': sum(r['methods']['R']['target_localized'] for r in changed),
        'AuditWrongAccepted': wrong, 'AuditControlPredictions': total,
    }
    policies = _read(repo / 'results' / 'source_policy' / 'summary.json')
    policy_rows = []
    for row in policies:
        assert row['python_sparql_agree']
        name = {'source_file': 'Source-file digest', 'filename_family': 'Filename family',
                'source_cluster': 'Source cluster'}[row['policy']]
        policy_rows.append([NAMES[row['dataset']], name, str(row['groups']),
                            str(row['groups_spanning_partitions'])])
        if row['policy'] == 'filename_family':
            numbers['KFamilyGroups'] = row['groups']
            numbers['KFamilyOverlap'] = row['groups_spanning_partitions']
            numbers['KFamilyUnmatched'] = row['unmatched_records']
        elif row['policy'] == 'source_cluster':
            numbers['SClusterGroups'] = row['groups']
            numbers['SClusterOverlap'] = row['groups_spanning_partitions']
    latex_table(generated / 'source_policy_table.tex',
                'Unmodified source manifests under different isolation policies. '
                'Cross-split counts groups appearing in more than one partition. '
                'Kather filename families are inferred identifiers, not verified patients.',
                'tab:source-policy', 'llrr', ['Dataset', 'Grouping policy', 'Groups', 'Cross-split'], policy_rows)
    cost_rows, full_cost = [], {}
    plot = ['% Medians from measured repetitions; all coordinate tables are supplied.\n',
            '\\begin{tikzpicture}[x=1cm,y=1cm]\n']
    colors = {'L': 'sefBlue', 'S': 'sefOrange', 'J': 'sefGreen', 'R': 'sefPurple'}
    styles = {'L': 'mark=*,solid', 'S': 'mark=square*,dashed',
              'J': 'mark=triangle*,densely dotted', 'R': 'mark=diamond*,dashdotted'}
    for dataset_index, dataset in enumerate(NAMES):
        x = 1.35 if dataset_index == 0 else 7.45
        dataset_rows = [r for r in scaling if r['dataset'] == dataset]
        max_records = max(r['records'] for r in dataset_rows)
        plot.append('\\begin{axis}[sef axis,anchor=south west,at={(' + str(x) + 'cm,1.35cm)},'
                    'width=4.5cm,height=3.55cm,xmode=log,ymode=log,'
                    'xlabel={Prediction records},ylabel={Time (ms)},'
                    'xmin=28,xmax=' + str(max_records * 1.15) + ','
                    'xtick={32,128,512,' + str(max_records) + '},'
                    'xticklabels={32,128,512,' + str(max_records) + '}]\n')
        for method in METHODS:
            values = []
            for row in sorted([r for r in dataset_rows if r['method'] == method], key=lambda r: r['records']):
                measurements = row['measurements']
                assert len(measurements) == 3 and not any(m['rejected'] for m in measurements)
                q1, median, q3 = _quartiles([1000 * m['total_seconds'] for m in measurements])
                values.append([row['records'], median, q1, q3])
                if row['records'] == max_records:
                    build = np.median([1000 * m['representation_seconds'] for m in measurements])
                    hashed = np.median([1000 * m['hash_seconds'] for m in measurements])
                    full_cost[dataset + '/' + method] = median
                    cost_rows.append([NAMES[dataset], method, f'{median:.1f} [{q1:.1f}, {q3:.1f}]',
                                      f'{build:.1f}', f'{hashed:.1f}'])
            filename = f'{dataset}_audit_cost_{method}.dat'
            np.savetxt(figures / 'data' / filename, values, fmt='%.17g',
                       header='records median_ms q1_ms q3_ms', comments='')
            plot.append('\\addplot[' + colors[method] + ',' + styles[method] + ',mark size=1.5pt,line width=0.8pt] '
                        'table[x=records,y=median_ms] {figures/data/' + filename + '};\n')
        plot.append('\\end{axis}\n')
    plot += ['\\node[anchor=south,font=\\fontsize{9.4}{11}\\selectfont] at (3.6,5.15) {Kather 2016};\n',
             '\\node[anchor=south,font=\\fontsize{9.4}{11}\\selectfont] at (9.7,5.15) {SIPaKMeD};\n']
    # Scope the manual plot marks so their graphics state cannot affect titles.
    # One shared legend below the axes stays clear of all data.
    plot.append('\\begin{scope}\n')
    for index, method in enumerate(METHODS):
        x = 4.025 + index * 1.15
        mark = styles[method].split(',')[0]
        plot.append('\\draw[' + colors[method] + ',' + styles[method] + ',line width=0.8pt] '
                    f'({x:.3f},0.16) -- ({x + 0.5:.3f},0.16);\n')
        plot.append('\\path plot[' + mark + ',mark size=1.5pt,mark options={draw='
                    + colors[method] + ',fill=' + colors[method] + '}] coordinates {'
                    + f'({x + 0.25:.3f},0.16)' + '};\n')
        plot.append('\\node[anchor=west,font=\\fontsize{6.5}{7.5}\\selectfont] '
                    + f'at ({x + 0.57:.3f},0.16) ' + '{' + method + '};\n')
    plot += ['\\end{scope}\n',
             '\\pgfresetboundingbox\n\\path[use as bounding box] (0,0) rectangle (12.2,5.85);\n',
             '\\end{tikzpicture}\n']
    (figures / 'audit_costs.tex').write_text(''.join(plot), encoding='utf-8')
    (figures / 'audit_architecture.tex').write_text(ARCHITECTURE, encoding='utf-8')
    for name in ['audit_costs', 'audit_architecture']:
        (figures / 'standalone' / (name + '.tex')).write_text(
            '\\documentclass[tikz,border=0pt]{standalone}\n\\usepackage[T1]{fontenc}\n'
            '\\input{figures/tikz-settings}\n\\begin{document}\n'
            '\\input{figures/' + name + '}\n\\end{document}\n', encoding='utf-8')
    latex_table(generated / 'audit_cost_table.tex',
                'Full exports: 2,000 Kather and 1,722 SIPaKMeD observations. '
                'Total is median [Q1, Q3] over three repetitions, in ms. '
                'Build is representation construction; hash is included within the audit portion of total.',
                'tab:audit-cost', 'lllrr', ['Dataset', 'Method', 'Total ms [Q1, Q3]', 'Build ms', 'Hash ms'], cost_rows)
    numbers['KCostRatio'] = f"{full_cost['kather2016/R'] / full_cost['kather2016/J']:.1f}"
    numbers['SCostRatio'] = f"{full_cost['sipakmed/R'] / full_cost['sipakmed/J']:.1f}"
    (generated / 'audit_numbers.tex').write_text(
        '\n'.join('\\newcommand{\\' + name + '}{' + str(value) + '}' for name, value in numbers.items()) + '\n',
        encoding='utf-8')
    analysis = {'numbers': numbers, 'accepted_control_prediction_errors': correctness,
                'family_counts_recomputed': counts, 'full_export_median_ms': full_cost,
                'raw_cases_and_summary_agree': True,
                'signal_labels_and_prediction_ids_match_manifests': True}
    (audit_root / 'analysis.json').write_text(json.dumps(analysis, indent=2) + '\n', encoding='utf-8')
    from .audit import sha256
    manifest = {
        'sources': {name: sha256((audit_root / name).read_bytes())
                    for name in ['configuration.json', 'cases.jsonl', 'summary.json', 'scaling.json', 'analysis.json']},
        'source_policy_summary_sha256': sha256((repo / 'results' / 'source_policy' / 'summary.json').read_bytes()),
        'report_generator_sha256': sha256(Path(__file__).read_bytes()),
        'cost_coordinate_tables': {p.name: sha256(p.read_bytes()) for p in
                                   sorted((figures / 'data').glob('*_audit_cost_*.dat'))},
        'figure_sources': {name: sha256((figures / (name + '.tex')).read_bytes())
                           for name in ['audit_architecture', 'audit_costs']},
    }
    (figures / 'audit_plot_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(numbers, indent=2))
    return analysis
