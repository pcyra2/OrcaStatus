# OrcaStatus

[![tests](https://github.com/pcyra2/OrcaStatus/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/pcyra2/OrcaStatus/actions/workflows/tests.yml)
[![coverage](https://img.shields.io/endpoint?url=https://pcyra2.github.io/OrcaStatus/coverage-badge.json)](https://pcyra2.github.io/OrcaStatus/testing.html)

**OrcaStatus** tracks, summarises and plots [ORCA](https://www.faccts.de/orca/) quantum chemistry jobs,
while they run or after they finish. Run `orcastatus` inside a job directory and it will:

- **Detect the job type** from the `.inp` file: single point (including MP2/CCSD(T)/DLPNO), Opt, OptTS,
  Freq, NEB/NEB-CI/NEB-TS, IRC, and relaxed Scan/ScanTS.
- **Summarise the key data**: method, charge/multiplicity, final energy, HOMO/LUMO gap, the per-cycle
  convergence table, imaginary modes and thermochemistry, the NEB barrier, IRC end points, the scan
  table, the T1 diagnostic and (T) correction, and any ORCA errors.
- **Classify the job state** as RUNNING, COMPLETED, COMPLETED (NOT CONVERGED), FAILED or STOPPED/KILLED.
- **Estimate the time to completion** of a running job by extrapolating the convergence of the
  current stage.
- **Plot energies with plotly** (HTML/PNG/PDF), opened in the browser, or drawn as ASCII when there is
  no display (e.g. on an HPC login node).

```bash
pip install -e .
orcastatus path/to/job          # one-off summary and plot
orcastatus --watch 30           # live view until the job stops
```

```{toctree}
:maxdepth: 2
:caption: User guide

installation
usage
library
```

```{toctree}
:maxdepth: 2
:caption: Reference

how-it-works
data-model
api/index
```

```{toctree}
:maxdepth: 2
:caption: Developer guide

developer
testing
```

## Indices

- {ref}`genindex`
- {ref}`modindex`
- {ref}`search`
