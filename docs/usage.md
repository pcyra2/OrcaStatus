# Command-line usage

Run `orcastatus` in an ORCA job directory, or pass the directory as an argument:

```bash
orcastatus                    # job in the current directory
orcastatus path/to/job        # another directory
orcastatus --watch 30         # refresh every 30 s until the job stops; the browser tab auto-reloads
orcastatus --ascii            # terminal plot as well
orcastatus --no-plot          # summary only
orcastatus --json > job.json  # everything that was parsed
orcastatus -i opt.inp -o slurm-1234.out   # explicit files
```

`python -m orcastatus` works the same way.

## Finding the job files

By default the newest `.inp` that has a matching `.out` is used. Helper inputs without a `!` line (such
as xtb `$constrain` files) are skipped. If no `.out` matches, the newest `*.out`/`*.log` that carries the
ORCA banner is used instead, so a SLURM log works as the output. Use `-i`/`-o` to choose the files.

## Options

```{eval-rst}
.. argparse::
   :module: orcastatus.cli
   :func: build_parser
   :prog: orcastatus
```

## Job types

The job type is decided from the `!` keywords and `%` blocks of the input, in this order of precedence:
NEB > IRC > ScanTS > Scan > OptTS > Opt > Freq > SP.

| `job_type` | Detected from | Stages |
|---|---|---|
| `sp` | none of the below | `sp` |
| `freq` | `Freq`, `NumFreq` or `AnFreq` only | `freq` |
| `opt` | `Opt`, `TightOpt`, `LooseOpt`, … | `opt` (+ `freq`) |
| `optts` | `OptTS` | `optts` (+ `freq`) |
| `scan` | a `Scan` block in `%geom` | `scan` (+ `freq`) |
| `scants` | `ScanTS` | `scan`, `optts` (+ `freq`) |
| `irc` | `IRC` | `irc` (+ `freq`) |
| `neb` | `NEB`, `NEB-CI` | `neb` (+ `freq`) |
| `neb-ts` | `NEB-TS` | `neb`, `optts` (+ `freq`) |

A frequency keyword adds a trailing `freq` stage. Single points with MP2, CCSD(T), DLPNO and similar
methods are flagged as correlated (`spec["is_cc"]`), which adds the CC iterations, T1 diagnostic and (T)
correction to the summary.

## Job states

| State | Meaning |
|---|---|
| `RUNNING` | An `orca` process has the job directory as its working directory, or the output was written less than `--stale` minutes ago. |
| `COMPLETED` | `ORCA TERMINATED NORMALLY` was printed. |
| `COMPLETED (NOT CONVERGED)` | ORCA terminated normally, but an optimisation hit MaxIter, the NEB failed to converge, or the SCF did not converge. |
| `FAILED` | No normal termination, no running process, and ORCA printed errors. |
| `STOPPED/KILLED` | No normal termination, no running process, no errors, and the output has been silent for longer than `--stale`. This is typically a job killed by the scheduler. |

## Time estimates

For a running job, OrcaStatus finds the stage currently running (the last stage present in the output,
ignoring `freq`) and extrapolates its convergence measure towards the threshold. The measure is fitted
log-linearly over the last 5 points ({func}`orcastatus.progress.iterations_to_converge`), and the result
is multiplied by the recent time per iteration.

| Stage | Convergence measure |
|---|---|
| Opt / OptTS | worst value/tolerance ratio over the convergence criteria |
| NEB | max\|Fp\| (and max\|F(CI)\| once the climbing image is on) |
| IRC | max\|G\| of the current branch |
| SCF | \|ΔE\| against `TolE` |
| CC | the residual |
| Scan | steps left × mean step time, plus the current step |

The estimates are rough guides. They do not cover stages that have not started yet, such as a Freq
calculation after an Opt or the (T) step after CCSD; the summary notes which stages are excluded. If the
trend is not yet downwards, no estimate is given, but an upper bound is shown if MaxIter is known.

## Plots

Plots are written as `orcastatus_<input>.html` (and `.png`/`.pdf` with kaleido) in the job directory, or
in `--plot-dir`. The first panel is the headline energy plot for the job type (NEB path, IRC path, scan
profile, optimisation energy, or SCF energy for a single point), followed by the convergence panels.

- With a display, the HTML plot opens in the browser. With `--watch`, the page reloads itself at the
  watch interval.
- Without a display, or with `--ascii`, the headline panel is drawn in the terminal.
