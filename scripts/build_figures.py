"""Compile the four standalone TikZ sources into cached vector PDFs."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--paper-root', type=Path, default=Path('paper'))
parser.add_argument('--compiler', default='auto',
                    help='auto, latexmk, pdflatex, tectonic, or an executable path')
parser.add_argument('--figures', nargs='+', help='Optional standalone figure names to rebuild')
args = parser.parse_args()
paper = args.paper_root.resolve()
compiler = args.compiler
if compiler == 'auto':
    compiler = next((shutil.which(name) for name in ['latexmk', 'pdflatex', 'tectonic']
                     if shutil.which(name)), None)
    if compiler is None:
        parser.error('Install a TeX compiler or use --compiler PATH. '
                     'Overleaf renders inline TikZ without this script.')
kind = Path(compiler).stem.lower()
if kind not in {'latexmk', 'pdflatex', 'tectonic'}:
    parser.error('Supported compilers: latexmk, pdflatex, tectonic.')
available = sorted(p.stem for p in (paper / 'figures' / 'standalone').glob('*.tex'))
names = args.figures or available
if set(names) - set(available):
    parser.error('Unknown figure name; choose from: ' + ', '.join(available))
for name in names:
    source = Path('figures') / 'standalone' / f'{name}.tex'
    with tempfile.TemporaryDirectory(dir=paper / 'figures', prefix='.build-') as temp:
        build = Path(temp).resolve()
        assert build.is_relative_to(paper / 'figures')
        temporary_source = None
        if kind == 'tectonic':
            # Tectonic resolves inputs relative to its root source file.
            # Put a temporary wrapper at paper/ so figure/data paths resolve
            # exactly as they do in the article and in a pdfLaTeX build.
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=paper, prefix='_tikz_' + name + '_',
                                             suffix='.tex', delete=False) as handle:
                handle.write((paper / source).read_text(encoding='utf-8'))
                temporary_source = Path(handle.name)
            command = [compiler, '--outdir', str(build), str(temporary_source)]
            built_pdf = build / (temporary_source.stem + '.pdf')
        else:
            command = [compiler]
            if kind == 'latexmk':
                command.append('-pdf')
            command += ['-interaction=nonstopmode', '-halt-on-error',
                        '-output-directory=' + str(build), str(source)]
            built_pdf = build / f'{name}.pdf'
        try:
            subprocess.run(command, cwd=paper, check=True)
            shutil.copy2(built_pdf, paper / 'figures' / f'{name}.pdf')
        finally:
            if temporary_source is not None:
                temporary_source.unlink()
    print('Built', name + '.pdf', 'from TikZ', flush=True)
