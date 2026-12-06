"""PyCharm entry point: run the historical ERCOT study.

Press Run with no arguments for the offline historical study.
Use --synthetic for the original demo; --audit-only for source checks.
"""
import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def execute_notebook():
    # Use the kernel installed inside this project's virtual environment.
    os.environ['JUPYTER_PATH'] = str(ROOT / '.venv/share/jupyter') + os.pathsep + os.environ.get('JUPYTER_PATH', '')
    import nbformat
    from nbclient import NotebookClient
    notebook = nbformat.read(ROOT / 'notebooks/ERCOT_Historical_Study.ipynb', as_version=4)
    client = NotebookClient(notebook, timeout=600, kernel_name='optimization-project',
                            resources={'metadata': {'path': str(ROOT)}})
    client.execute()
    target = ROOT / 'results/ERCOT_Historical_Study_executed.ipynb'
    nbformat.write(notebook, target)
    print('Executed notebook saved to', target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--audit-only', action='store_true')
    group.add_argument('--execute-notebook', action='store_true')
    group.add_argument('--synthetic', action='store_true')
    args = parser.parse_args()
    print('Renewable Energy Portfolio | Noah Tan and Danilo Ruberti')
    print('Project:', ROOT)
    from energy.audit import audit_sources
    audit_sources(ROOT)
    if args.audit_only:
        return
    if args.execute_notebook:
        execute_notebook()
    elif args.synthetic:
        print('\nRunning the SYNTHETIC demonstration, separate from the raw ERCOT data.\n')
        from energy.demo import run_demo
        run_demo(ROOT)
    else:
        from energy.study import run_study
        run_study(ROOT)
    print('\nFinished. See results/ercot and figures/ercot; assumptions are in config/ercot_assumptions.json.')


if __name__ == '__main__':
    main()
