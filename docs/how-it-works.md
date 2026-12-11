# How it works

These flowcharts follow one run of `orcastatus`, from the command line down to the decisions behind the
job type, the job state and the time estimate. Function names link to the {doc}`api/index`. The dicts
passed between the steps (**spec**, **data**, **state**) are described in {doc}`data-model`.

## Overview

```{mermaid}
flowchart TD
    start(["orcastatus [DIR] [options]"]) --> args["cli.parse_args"]
    args --> find["inputs.find_job_files<br/>newest .inp that has a .out,<br/>else the newest ORCA log"]
    find -->|no .inp found| err(["error, exit code 1"])
    find --> spec["inputs.parse_input<br/>→ <b>spec</b>: job_type, stages, settings"]
    spec --> hasout{"output file<br/>exists?"}
    hasout -->|no| queued["'no ORCA output yet (queued?)'<br/>treated as RUNNING"]
    hasout -->|yes| data["outputs.parse_output<br/>→ <b>data</b>: energies, SCF, errors,<br/>one dict per stage started"]
    data --> state["progress.assess<br/>→ <b>state</b>: status, elapsed time, ETA"]
    state --> json{"--json?"}
    json -->|yes| dump["print spec, data and state as JSON"]
    json -->|no| summary["report.format_summary<br/>print the text summary"]
    summary --> noplot{"--no-plot?"}
    noplot -->|no| fig["plots.build_figure<br/>plots.export → HTML (+ PNG/PDF)"]
    fig --> display{"display, and<br/>no --ascii?"}
    display -->|yes| browser["open in the browser<br/>(once; the page reloads itself)"]
    display -->|no| ascii["ASCII plot in the terminal"]
    noplot -->|yes| watch
    browser --> watch
    ascii --> watch
    dump --> watch
    queued --> watch
    watch{"--watch N and<br/>status RUNNING?"}
    watch -->|yes| sleep["wait N seconds"] --> find
    watch -->|no| done(["exit"])
```

## Detecting the job type

{func}`~orcastatus.inputs.detect_job_type` checks the `!` keywords and `%` blocks of the input in a fixed
order; the first match wins. Each box shows the `job_type` (bold) and its `stages`. If a frequency
keyword is also present, a trailing `freq` stage is added (for example `opt` → `opt, freq`).

```{mermaid}
flowchart TD
    kw["! keywords and % blocks"] --> neb{"NEB keyword?"}
    neb -->|"NEB-TS"| nebts["<b>neb-ts</b><br/>neb, optts"]
    neb -->|"NEB, NEB-CI"| nebci["<b>neb</b><br/>neb"]
    neb -->|no| irc{"IRC?"}
    irc -->|yes| ircj["<b>irc</b><br/>irc"]
    irc -->|no| scants{"ScanTS?"}
    scants -->|yes| scantsj["<b>scants</b><br/>scan, optts"]
    scants -->|no| scan{"Scan block<br/>in %geom?"}
    scan -->|yes| scanj["<b>scan</b><br/>scan"]
    scan -->|no| optts{"OptTS?"}
    optts -->|yes| opttsj["<b>optts</b><br/>optts"]
    optts -->|no| opt{"Opt, TightOpt, …?"}
    opt -->|yes| optj["<b>opt</b><br/>opt"]
    opt -->|no| freq{"Freq, NumFreq<br/>or AnFreq?"}
    freq -->|yes| freqj["<b>freq</b><br/>freq"]
    freq -->|no| sp["<b>sp</b><br/>sp"]
```

## Parsing the output

{func}`~orcastatus.outputs.parse_output` runs the job-wide extractors once, then one extractor per stage.
A later stage of a compound job (the TS optimisation of `neb-ts` and `scants`) is parsed only from the
text after its banner, so it is **absent** from `data["stages"]` until it has started.

```{mermaid}
flowchart TD
    text["output text"] --> strip["textparse.strip_input_echo<br/>remove the echoed input"]
    strip --> common["outputs.common<br/>version, SCF, energies, orbitals,<br/>dipole, errors, terminated, run time"]
    common --> loop["for each stage in spec['stages']"]
    loop --> later{"later stage of a<br/>compound job?"}
    later -->|no| whole["use the whole text"]
    later -->|yes| banner{"its banner<br/>printed yet?"}
    banner -->|no| skip["skip: stage absent<br/>(not started)"]
    banner -->|yes| after["use the text after the banner"]
    whole --> ext["STAGE_EXTRACTORS[stage]<br/>opt_cycles, frequencies, neb, irc, scan"]
    after --> ext
    ext --> store["data['stages'][stage]"]
    store --> cc{"spec['is_cc']?"}
    skip --> cc
    cc -->|yes| ccx["outputs.coupled_cluster → data['cc']"]
    cc -->|no| out(["data"])
    ccx --> out
```

## Deciding the job state

{func}`~orcastatus.progress.job_status` needs no scheduler information: it looks at the output text,
the running processes (Linux `/proc`) and the output file's age.

```{mermaid}
flowchart TD
    s{"'ORCA TERMINATED<br/>NORMALLY' printed?"}
    s -->|yes| nc{"MaxIter reached, NEB failed,<br/>or SCF not converged?"}
    nc -->|yes| notconv(["COMPLETED (NOT CONVERGED)"])
    nc -->|no| completed(["COMPLETED"])
    s -->|no| proc{"an orca process has the<br/>job directory as its cwd?"}
    proc -->|yes| running(["RUNNING"])
    proc -->|no| errs{"ORCA errors<br/>in the output?"}
    errs -->|yes| failed(["FAILED"])
    errs -->|no| age{"output written in the<br/>last --stale minutes?"}
    age -->|yes| running2(["RUNNING"])
    age -->|no| stopped(["STOPPED/KILLED"])
```

## Estimating the time left

Only RUNNING jobs get an estimate. {func}`~orcastatus.progress.estimate` treats the last stage present
in `data["stages"]` (ignoring `freq`) as the one running, and extrapolates its convergence measure with
{func}`~orcastatus.progress.iterations_to_converge`.

```{mermaid}
flowchart TD
    run["RUNNING job"] --> pick["running stage = last stage present<br/>(ignoring freq; sp if none)"]
    pick --> which{"stage"}
    which -->|"opt / optts"| eo["estimate_opt<br/>worst value / tolerance"]
    which -->|neb| en["estimate_neb<br/>max force on the path / threshold"]
    which -->|irc| ei["estimate_irc<br/>max gradient of the current branch"]
    which -->|scan| es["estimate_scan<br/>steps left × mean step time<br/>+ the current step's optimisation"]
    which -->|sp| esp{"CC iterations<br/>started?"}
    esp -->|yes| ecc["estimate_cc: residual"]
    esp -->|no| escf["estimate_scf: SCF energy change"]
    eo & en & ei & ecc & escf --> fit["iterations_to_converge<br/>log-linear fit of the last 5 points<br/>→ iterations left (capped at MaxIter)"]
    fit --> time["remaining time = iterations left<br/>× recent time per iteration"]
    es --> notes
    time --> notes["add notes for later stages<br/>that are not estimated"]
    notes --> eta(["state['eta']"])
```
