# Data model

OrcaStatus is a linear pipeline. Every stage passes **plain dicts**, which is what makes `--json` work:

```text
find_job_files(dir)              -> (inp, out)
parse_input(inp)                 -> spec    what the job is
parse_output(text, spec, out)    -> data    what the output contains
assess(out, spec, data)          -> state   status, elapsed time and ETA
report.format_summary / plots.build_figure
```

`orcastatus --json` prints `{"input", "output", "spec", "data", "state"}`, so the quickest way to see
these dicts for a real job is:

```bash
orcastatus path/to/job --json | less
```

Energies are in Hartree (Eh) unless the key says otherwise (`_kcal`, `_ev`). Times are in seconds. A
value that was not found in the file is `None`.

## spec

Returned by {func}`orcastatus.inputs.parse_input`.

| Key | Type | Meaning |
|---|---|---|
| `input` | str | path of the `.inp` file |
| `method` | str | all `!` lines joined, e.g. `"r2SCAN-3c Opt"` |
| `keywords` | list[str] | upper-cased `!` keywords, sorted |
| `job_type` | str | `sp`, `freq`, `opt`, `optts`, `scan`, `scants`, `irc`, `neb` or `neb-ts` (see {doc}`usage`) |
| `stages` | list[str] | the stages in run order, e.g. `["neb", "optts", "freq"]` |
| `is_cc` | bool | a correlated method (MP2, CCSD, DLPNO, …) is requested |
| `nprocs` | int | from `%pal nprocs` or a `PALn` keyword (default 1) |
| `maxcore` | int | `%maxcore` in MB |
| `charge`, `mult` | int | from the `* xyz`/`* xyzfile` line |
| `coord_file` | str | the file named on a `* xyzfile` line |
| `geom_maxiter` | int | `%geom MaxIter` |
| `scan` | list[dict] | scan coordinates: `{"type": "B"/"A"/"D"/"T", "atoms", "start", "end", "steps"}` |
| `scan_total_steps` | int | product of the steps of all scan coordinates |
| `neb_images` | int | `%neb NImages` |
| `irc_maxiter` | int | `%irc MaxIter` |

## data

Returned by {func}`orcastatus.outputs.parse_output`. The top level holds the fields found for every job
type ({func}`~orcastatus.outputs.common`):

| Key | Meaning |
|---|---|
| `version`, `host`, `start_time` | ORCA version, host name and start time as printed |
| `mpi_procs` | number of MPI processes |
| `n_atoms`, `n_basis`, `n_electrons`, `charge`, `mult` | system size and state |
| `scf` | rows of the **last** SCF run: `[iteration, energy, ΔE, time_s]` |
| `scf_runs` | number of SCF runs so far (one per geometry, image, …) |
| `scf_maxiter`, `scf_tole` | SCF MaxIter and TolE |
| `scf_converged` | the last SCF converged (`None` if no SCF yet) |
| `final_energies`, `final_energy` | every `FINAL SINGLE POINT ENERGY`, and the last one |
| `homo`, `lumo`, `gap_ev` | frontier orbitals of the last orbital block (absent if not printed) |
| `dipole_debye`, `s2` | dipole magnitude and ⟨S²⟩ |
| `errors`, `warnings` | unique error and warning lines |
| `terminated` | `ORCA TERMINATED NORMALLY` was printed |
| `run_time_s` | `TOTAL RUN TIME` (only once the job has finished) |
| `stages` | one dict per stage, see below |
| `cc` | coupled-cluster data, present only when `spec["is_cc"]` |

### data["stages"]

`data["stages"][stage]` is filled by `STAGE_EXTRACTORS[stage]` in {mod}`orcastatus.outputs`.

:::{important}
A stage that has **not started yet** is absent from `data["stages"]`. For compound jobs (`neb-ts`,
`scants`) the TS optimisation is parsed only from the text after the `TS OPTIMIZATION` banner, so
`"optts"` appears only once that banner has been printed. {func}`orcastatus.progress.estimate` uses this
to tell which stage is running.
:::

**`opt` / `optts`** ({func}`~orcastatus.outputs.opt_cycles`)

- `cycles`: one dict per cycle, with:
  - `cycle` and `energy`
  - `criteria`: `{name: {"value", "tol", "ok"}}` for Energy change, RMS/MAX gradient and RMS/MAX step
  - `time_s`
  - `ts_eigenvalue` and `neg_eigenvalues` (TS searches only)
- `maxiter`, `converged`, `maxiter_reached`

**`freq`** ({func}`~orcastatus.outputs.frequencies`); empty until the frequencies are printed

- `frequencies` (cm⁻¹, zero modes removed) and `imaginary`
- `temperature`
- `zpe`, `enthalpy`, `entropy_corr`, `gibbs`, `g_minus_eel` (Eh)

**`neb`** ({func}`~orcastatus.outputs.neb`)

- `images` and `maxiter`
- `iterations`: `{"iteration", "image", "de", "max_fp", "rms_fp", "max_fci", "rms_fci"}`
- `threshold_max_fp`
- `converged` and `failed` (`failed` means MaxIter was reached)
- `path`: the final path summary, `{"image", "distance", "energy", "de_kcal", "marker"}`
- `ci_image`: the climbing image or TS image
- `profile`: the latest interpolated profile from `<stem>.final.interp` or `<stem>.interp`
  (`{"iteration", "source", "distance", "energy"}`), or `None`

**`irc`** ({func}`~orcastatus.outputs.irc`)

- `direction` and `maxiter`
- `forward`, `backward`: steps `{"step", "energy", "de_kcal", "max_g", "rms_g"}`
- `threshold_max_g`
- `converged_directions`: the number of branches that have converged
- `path`: the final summary, `{"step", "energy", "de_kcal", "ts"}`

**`scan`** ({func}`~orcastatus.outputs.scan`)

- `parameters`: `(type, atoms, steps)` tuples
- `total_steps` and `done`
- `steps`: one dict per step, `{"step", "coords", "energy", "cycles", "converged", "cycle_times", "opt"}`;
  `opt` has the same structure as an opt stage
- `results`: the final surface table, one row per point, with the energy last

**`sp`**: an empty dict. The single-point data is in the top level and in `data["cc"]`.

### data["cc"]

From {func}`~orcastatus.outputs.coupled_cluster`; present only for correlated jobs.

- `mp2`: the MP2 correlation energy
- `iterations`: `{"iter", "energy", "corr", "delta", "residual", "time_s"}`
- `residual_tol`, `maxiter` and `converged`
- `t1`: the T1 diagnostic
- `triples`, `e_ccsd`, `e_ccsd_t`

## state

Returned by {func}`orcastatus.progress.assess`.

| Key | Meaning |
|---|---|
| `status` | one of `RUNNING`, `COMPLETED`, `COMPLETED (NOT CONVERGED)`, `FAILED`, `STOPPED/KILLED` |
| `elapsed_s` | wall time so far (or the total run time once finished) |
| `elapsed_approx` | `True` if the start time had to be guessed from file modification times |
| `eta` | `None` unless the job is `RUNNING`; otherwise the dict below |

`state["eta"]`:

| Key | Meaning |
|---|---|
| `stage` | the stage being estimated |
| `done`, `left` | units (cycles, iterations, steps) done and estimated to go; `left` is `None` if there is no downward trend yet |
| `progress` | `done / (done + left)`, or `None` |
| `sec_per_unit` | recent mean time per unit |
| `remaining_s` | estimated seconds to go, or `None` |
| `upper_bound_s` | time to go if MaxIter is reached |
| `finish` | estimated finish time as text, e.g. `"Fri 11 Dec 16:40"` (only if `remaining_s` is known) |
| `note` | what is being counted, and which later stages are not included |
