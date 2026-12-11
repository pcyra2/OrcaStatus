# Installation

OrcaStatus needs Python 3.10 or newer. The only required dependency is
[plotly](https://plotly.com/python/).

```bash
git clone https://github.com/pcyra2/OrcaStatus.git
cd OrcaStatus
pip install -e .            # plotly only (HTML plots)
```

## Optional extras

| Extra | Installs | Needed for |
|---|---|---|
| `export` | `kaleido` | PNG and PDF plot export. Kaleido drives a headless Chrome/Chromium, so one must be available. |
| `test` | `pytest` | Running the test suite. |
| `docs` | `sphinx`, `furo`, `myst-parser`, `sphinx-argparse` | Building this documentation. |

```bash
pip install -e .[export]          # + PNG/PDF
pip install -e .[test,docs]       # development
```

Without kaleido, OrcaStatus still writes the HTML plot and prints a warning for the PNG/PDF files.

## Platform notes

- Detecting whether a job is still running uses Linux `/proc` (an `orca` process whose working directory
  is the job directory). On other systems, or for jobs running on another node, the state falls back
  to how long ago the output was last written (see `--stale` in {doc}`usage`).
- On machines without a display, such as HPC login nodes, plots are drawn as ASCII in the terminal.
