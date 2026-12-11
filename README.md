# OrcaStatus

[![docs](https://github.com/pcyra2/OrcaStatus/actions/workflows/docs.yml/badge.svg)](https://pcyra2.github.io/OrcaStatus/)

**Documentation:** https://pcyra2.github.io/OrcaStatus/

Track, summarise and plot [ORCA](https://www.faccts.de/orca/) quantum chemistry jobs, while they run or after they finish.

Run `orcastatus` inside a job directory. It does the following:

- **Detects the job type** from the `.inp` file:
  - single point, including MP2/CCSD(T)/DLPNO
  - Opt and OptTS
  - Freq
  - NEB, NEB-CI and NEB-TS
  - IRC
  - relaxed Scan and ScanTS
- **Summarises the key data:**
  - method, charge/multiplicity, atoms and basis functions
  - final energy, HOMO/LUMO gap and dipole
  - the per-cycle convergence table
  - imaginary modes and thermochemistry (ZPE, H, G)
  - NEB barrier and climbing image
  - IRC end points
  - the scan table
  - T1 diagnostic and (T) correction
  - ORCA errors
- **Classifies the job state** as RUNNING, COMPLETED, COMPLETED (NOT CONVERGED), FAILED or STOPPED/KILLED.
- **Estimates time to completion** for running jobs by extrapolating the convergence of the current stage. Examples are gradient/tolerance for geometry steps, max|Fp| for NEB, max|G| for IRC, ΔE for the SCF and the residual for CC. Scans use the number of steps left.
- **Plots energies with plotly.** Plots are written as `orcastatus_<input>.html/.png/.pdf` in the job directory:
  - With a display, the plot opens in the browser.
  - Without one (e.g. on an HPC login node), an ASCII plot is printed instead.

## Installation

```bash
pip install -e .            # plotly only (HTML output)
pip install -e .[export]    # + kaleido for PNG/PDF (needs Chrome/Chromium)
pip install -e .[docs]      # + Sphinx, to build the docs locally
```

## Usage

```bash
orcastatus                    # job in the current directory
orcastatus path/to/job        # another directory
orcastatus --watch 30         # refresh every 30 s until the job stops; the browser tab auto-reloads
orcastatus --ascii            # terminal plot as well
orcastatus --no-plot          # summary only
orcastatus --json > job.json  # everything that was parsed
orcastatus -i opt.inp -o slurm-1234.out   # explicit files
```

| Option | Meaning |
|---|---|
| `-i/--input`, `-o/--output` | Choose the input/output file. By default the newest `.inp` with a matching `.out` is used. If there is no matching `.out`, the newest file carrying the ORCA banner is used, such as a SLURM log. |
| `-w/--watch N` | Re-parse every N seconds while the job is RUNNING |
| `--no-show` | Write the plot files but do not open a browser |
| `--plot-dir D` | Where to write the plot files |
| `--stale MIN` | Treat the job as stopped when no `orca` process is running in the directory and the output has been silent for MIN minutes (default 30) |

The estimates are rough guides. They do not cover stages that have not started yet, such as a Freq calculation after an Opt or the (T) step after CCSD; the summary notes which stages are excluded.

## As a library

```python
from orcastatus import find_job_files, parse_input, parse_output, assess
inp, out = find_job_files("path/to/job")
spec = parse_input(inp)
data = parse_output(out.read_text(), spec, out)
state = assess(out, spec, data)
```

## Layout

| Module | Role |
|---|---|
| `textparse.py` | regex helpers shared by all parsers |
| `inputs.py` | finds the job files, parses the `.inp` and detects the job type |
| `outputs.py` | one small extractor per stage (SCF, opt, freq, NEB, IRC, scan, CC) |
| `progress.py` | job status, elapsed time and the shared convergence-extrapolation ETA |
| `plots.py` | plotly figures, export, browser/ASCII display |
| `report.py` | text summary |
| `cli.py` | command line and watch loop |

## Tests

`tests/jobs/` holds real ORCA 6.1 runs of small molecules, one per job type. They were generated with `tests/jobs/run_jobs.sh`. Running jobs are simulated by truncating these outputs.

```bash
ORCA=/path/to/orca bash tests/jobs/run_jobs.sh   # regenerate the fixtures (optional)
pytest
```
