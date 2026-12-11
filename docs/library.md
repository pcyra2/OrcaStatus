# Using OrcaStatus as a library

The command line is a thin layer over four functions, exported from the top-level package. Every stage
passes plain, JSON-serialisable dicts, described in {doc}`data-model`.

```python
from orcastatus import find_job_files, parse_input, parse_output, assess

inp, out = find_job_files("path/to/job")      # Path objects; out may be None
spec = parse_input(inp)                       # what the job is
data = parse_output(out.read_text(), spec, out)   # what the output contains
state = assess(out, spec, data)               # status, elapsed time, ETA
```

## Examples

Collect the final energies and states of many jobs:

```python
from pathlib import Path
from orcastatus import find_job_files, parse_input, parse_output, assess

for job in sorted(Path("runs").iterdir()):
    try:
        inp, out = find_job_files(job)
    except FileNotFoundError:
        continue
    if out is None:
        print(job.name, "no output yet")
        continue
    spec = parse_input(inp)
    data = parse_output(out.read_text(errors="replace"), spec, out)
    state = assess(out, spec, data)
    print(f"{job.name:20s} {spec['job_type']:8s} {state['status']:28s} {data['final_energy']}")
```

Check a transition state for a single imaginary mode:

```python
freq = data["stages"].get("freq")
if freq and len(freq["imaginary"]) == 1:
    print(f"TS confirmed: {freq['imaginary'][0]:.1f} cm-1, G = {freq['gibbs']:.6f} Eh")
```

Build the text summary or the plotly figure yourself:

```python
from orcastatus.report import format_summary
from orcastatus.plots import build_figure

print(format_summary(spec, data, state))
fig = build_figure(spec, data, title=inp.name)   # None if there is nothing to plot
if fig is not None:
    fig.write_html("job.html")
```

## Notes

- {func}`~orcastatus.outputs.parse_output` takes the output **text**, not a path. The path is only used
  to find NEB `.interp` files next to the output.
- {func}`~orcastatus.progress.assess` reads the output's modification time and `/proc`, so call it on
  the real file. Pass `now=` to get reproducible results in tests.
- A stage that has not started yet is **absent** from `data["stages"]`. Use `.get()` rather than
  indexing.
