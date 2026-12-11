"""Extract data from ORCA output text.

Every extractor is a small function ``f(text) -> dict`` built on the helpers in
:mod:`orcastatus.textparse`. :func:`parse_output` runs the common extractors and
then one extractor per stage of the job (see ``STAGE_EXTRACTORS``).
"""
import re
from pathlib import Path

from .textparse import NUM, between, find_all, find_last, split_on, strip_input_echo, table_rows

#: Regex for lines that count as ORCA errors.
ERROR_PATTERNS = r"(Error \(|ERROR|ABORTING|aborting the run|SCF NOT CONVERGED|did not converge|Unable to converge)"
#: Substrings of error-like lines that are not real errors.
HARMLESS = ("lambda equations have not converged",)
F = float


def _run_time_seconds(text):
    t = find_last(r"TOTAL RUN TIME:\s+(\d+) days (\d+) hours (\d+) minutes (\d+) seconds (\d+) msec", text, int)
    return t[0] * 86400 + t[1] * 3600 + t[2] * 60 + t[3] + t[4] / 1000 if t else None


def scf_iterations(text):
    """All SCF iteration rows grouped into SCF runs: ``[[(iter, E, dE, time), ...], ...]``."""
    rows = table_rows(text, rf"^[ \t]+(\d+)\s+(-\d+\.\d+)\s+({NUM})\s+\d\.\d+e[-+]\d+\s+.*?(\d+\.\d+)\s*$",
                      (int, F, F, F))
    runs = []
    for row in rows:
        if not runs or row[0] <= runs[-1][-1][0]:
            runs.append([])
        runs[-1].append(row)
    return runs


def orbital_energies(text):
    """HOMO/LUMO (Eh) from the last ORBITAL ENERGIES block (works for RHF and UHF)."""
    block = between(text, r"^ORBITAL ENERGIES")
    occ, virt = [], []
    for line in block.splitlines()[2:]:
        m = re.match(rf"^\s+\d+\s+(\d\.\d+)\s+({NUM})\s+{NUM}\s*$", line)
        if m:
            (occ if float(m.group(1)) > 0 else virt).append(float(m.group(2)))
        elif line.strip() and not re.match(r"^\s*(NO\s+OCC|SPIN|-+$)", line):
            break
    if not occ or not virt:
        return {}
    homo, lumo = max(occ), min(virt)
    return {"homo": homo, "lumo": lumo, "gap_ev": (lumo - homo) * 27.211386}


def _previous_line(text, pos):
    """The last non-blank line before position ``pos``."""
    for line in reversed(text[max(0, pos - 2000):pos].splitlines()):
        if line.strip():
            return line.strip()
    return ""


def messages(text):
    """Unique error lines and warning lines."""
    errors, last_start = [], -1
    for m in re.finditer(ERROR_PATTERNS, text):
        start = text.rfind("\n", 0, m.start()) + 1
        end = text.find("\n", m.end())
        line = text[start:end if end >= 0 else len(text)].strip()
        if start == last_start or any(h in line for h in HARMLESS):
            continue
        last_start = start
        # ORCA often prints the explanation on the line before "[file ...]: Error"
        previous = _previous_line(text, start)
        if any(e.startswith(line) for e in errors):
            continue
        if line.startswith("[file") and re.search(r"[A-Za-z]{3}", previous) and not re.search(ERROR_PATTERNS, previous):
            line = f"{line}  <- {previous}"
        errors.append(line)
    warnings = list(dict.fromkeys(l.strip() for l in re.findall(r"^[ \t]*WARNING[:!].*$", text, re.MULTILINE)))
    return {"errors": errors, "warnings": warnings}


def common(text):
    """Job-wide information available for every job type."""
    runs = scf_iterations(text)
    scf_settings = find_last(rf"Maximum # iterations\s+MaxIter\s+\.+\s+(\d+)[\s\S]*?Energy Change\s+TolE\s+\.+\s+({NUM})",
                             text, F)
    data = {
        "version": find_last(r"Program Version\s+(\S+)", text, str),
        "start_time": find_last(r"Starting time:\s+(.+?)\s*$", text, str),
        "host": find_last(r"Host name:\s+(\S+)", text, str),
        "mpi_procs": find_last(r"Program running with (\d+) parallel MPI", text, int),
        "n_atoms": find_last(r"Number of atoms\s+\.+\s+(\d+)", text, int),
        "n_basis": find_last(r"Number of basis functions\s+\.+\s+(\d+)", text, int),
        "n_electrons": find_last(r"Number of Electrons\s+NEL\s+\.+\s+(\d+)", text, int),
        "charge": find_last(r"Total Charge\s+Charge\s+\.+\s+(-?\d+)", text, int),
        "mult": find_last(r"Multiplicity\s+Mult\s+\.+\s+(\d+)", text, int),
        "scf_runs": len(runs),
        "scf": runs[-1] if runs else [],
        "scf_maxiter": int(scf_settings[0]) if scf_settings else None,
        "scf_tole": scf_settings[1] if scf_settings else None,
        "scf_converged": "SCF CONVERGED AFTER" in re.split(r"D-I-I-S|TRAH", text)[-1] if runs else None,
        "final_energies": find_all(rf"FINAL SINGLE POINT ENERGY\s+({NUM})", text),
        "dipole_debye": find_last(rf"Magnitude \(Debye\)\s+:\s+({NUM})", text),
        "s2": find_last(rf"Expectation value of <S\*\*2>\s+:\s+({NUM})", text),
        "terminated": "ORCA TERMINATED NORMALLY" in text,
        "run_time_s": _run_time_seconds(text),
    }
    data["final_energy"] = data["final_energies"][-1] if data["final_energies"] else None
    data.update(orbital_energies(text))
    data.update(messages(text))
    return data


def opt_cycles(text):
    """Geometry optimisation cycles: energy, convergence table, timing, TS-mode info."""
    cycles = []
    for block in split_on(r"GEOMETRY OPTIMIZATION CYCLE\s+\d+", text):
        criteria = {name: {"value": v, "tol": t, "ok": ok == "YES"} for name, v, t, ok in table_rows(
            block, rf"^[ \t]+(Energy change|RMS gradient|MAX gradient|RMS step|MAX step)\s+({NUM})\s+({NUM})\s+(YES|NO)",
            (str, F, F, str))}
        cycles.append({
            "cycle": find_last(r"GEOMETRY OPTIMIZATION CYCLE\s+(\d+)", block, int),
            "energy": find_last(rf"FINAL SINGLE POINT ENERGY\s+({NUM})", block),
            "criteria": criteria,
            "time_s": find_last(rf"Time for complete geometry iter\s*:\s+({NUM})", block),
            "ts_eigenvalue": find_last(rf"TS mode is mode number\s+\d+\s+with eigenvalue\s+({NUM})", block),
            "neg_eigenvalues": find_last(r"Hessian has\s+(\d+) negative eigenvalues", block, int),
        })
    return {
        "cycles": cycles,
        "maxiter": find_last(r"Max\. no of cycles\s+MaxIter\s+\.+\s+(\d+)", text, int),
        "converged": bool(re.search(r"OPTIMIZATION HAS CONVERGED", text)),
        "maxiter_reached": "reached the maximum number of" in text,
    }


def frequencies(text):
    """Vibrational frequencies (last block, as Recalc_Hess repeats it) and thermochemistry."""
    block = between(text, r"^VIBRATIONAL FREQUENCIES", r"^NORMAL MODES|^-+\s*\n\s*IR SPECTRUM")
    freqs = [f for f in find_all(rf"^[ \t]+\d+:\s+({NUM}) cm\*\*-1", block) if f != 0.0]
    if not freqs:
        return {}
    thermo = {key: find_last(pattern + rf"\s+\.*\s*({NUM}) Eh", text) for key, pattern in (
        ("zpe", r"Zero point energy"), ("enthalpy", r"Total enthalpy"),
        ("entropy_corr", r"Total entropy correction"), ("gibbs", r"Final Gibbs free energy"),
        ("g_minus_eel", r"G-E\(el\)"))}
    return {"frequencies": freqs, "imaginary": [f for f in freqs if f < 0],
            "temperature": find_last(rf"THERMOCHEMISTRY AT ({NUM})\s*K", text), **thermo}


def _interp_profile(out_path):
    """Latest NEB path profile from ``<stem>.final.interp`` or ``<stem>.interp``."""
    if out_path is None:
        return None
    for suffix in (".final.interp", ".interp"):
        path = Path(out_path).with_suffix(suffix)
        if path.exists():
            block = between(path.read_text(errors="replace"), r"^Iteration:", r"^Interp\.:")
            rows = table_rows(block, rf"^\s*({NUM})\s+({NUM})\s+({NUM})\s*$", (F, F, F))
            if rows:
                return {"iteration": find_last(r"Iteration:\s+(-?\d+)", block, int), "source": path.name,
                        "distance": [r[1] for r in rows], "energy": [r[2] for r in rows]}
    return None


def neb(text, out_path=None):
    """NEB iterations, convergence and the (latest) path profile."""
    rows = table_rows(text, rf"^[ \t]+([A-Z]+)\s+(\d+)\s+(\d+)\s+({NUM})\s+({NUM})\s+({NUM})\s+({NUM})(?:\s+({NUM})\s+({NUM}))?\s*$",
                      (str, int, int, F, F, F, F, lambda x: float(x) if x else None, lambda x: float(x) if x else None))
    iterations = {}
    for _, it, img, de, fmax, frms, ds, fci_max, fci_rms in rows:
        iterations[it] = {"iteration": it, "image": img, "de": de, "max_fp": fmax, "rms_fp": frms,
                          "max_fci": fci_max, "rms_fci": fci_rms}
    neb_text = re.split(TS_BANNER, text)[0]
    summary = table_rows(between(neb_text, r"^\s*PATH SUMMARY", r"^\s*$\n\s*$"),
                         rf"^[ \t]+(\d+)\s+({NUM})\s+({NUM})\s+({NUM})\s+({NUM})\s+({NUM})(.*)$", (int, F, F, F, F, F, str))
    thresholds = find_last(rf"^Convergence thresholds\s+({NUM})\s+({NUM})", neb_text, F)
    return {
        "images": find_last(r"Number of images \(incl\. end points\)\s+\.+\s+(\d+)", text, int),
        "maxiter": find_last(r"Max\. iterations\s+\.+\s+(\d+)", text, int),
        "iterations": [iterations[k] for k in sorted(iterations)],
        "threshold_max_fp": thresholds[0] if thresholds else find_last(rf"Switch-on CI threshold\s+({NUM})", text),
        "converged": bool(re.search(r"THE NEB OPTIMIZATION HAS CONVERGED|have converged successfully", text)),
        "failed": "Unable to converge" in text,
        "path": [{"image": r[0], "distance": r[1], "energy": r[2], "de_kcal": r[3], "marker": r[6].strip()} for r in summary],
        "ci_image": next((r[0] for r in summary if "CI" in r[6] or "TS" in r[6]), None),
        "profile": _interp_profile(out_path),
    }


def irc(text):
    """IRC steps per direction plus the final path summary."""
    directions = {}
    for block in split_on(r"\*\s+(?:FORWARD|BACKWARD) IRC\s+\*", text):
        name = find_last(r"\*\s+(FORWARD|BACKWARD) IRC\s+\*", block, str).lower()
        block = block.split("IRC PATH SUMMARY")[0]
        steps = {r[0]: r for r in table_rows(block, rf"^[ \t]+(\d+)\s+(-\d+\.\d+)\s+({NUM})\s+({NUM})\s+({NUM})\s*$",
                                             (int, F, F, F, F))}
        directions[name] = [{"step": s, "energy": e, "de_kcal": d, "max_g": g, "rms_g": r}
                            for s, e, d, g, r in (steps[k] for k in sorted(steps))]
    summary = table_rows(between(text, r"IRC PATH SUMMARY"), rf"^[ \t]+(\d+)\s+(-\d+\.\d+)\s+({NUM})\s+({NUM})\s+({NUM})(.*)$",
                         (int, F, F, F, F, str))
    thresholds = find_last(rf"^Convergence thresholds\s+({NUM})\s+({NUM})", text, F)
    return {
        "maxiter": find_last(r"Max\. no of cycles\s+MaxIter\s+\.+\s+(\d+)", text, int),
        "direction": find_last(r"Direction\s+\.+\s+(.+?)\s*$", text, str),
        "forward": directions.get("forward", []),
        "backward": directions.get("backward", []),
        "threshold_max_g": thresholds[0] if thresholds else None,
        "converged_directions": len(re.findall(r"THE IRC HAS CONVERGED", text)),
        "path": [{"step": r[0], "energy": r[1], "de_kcal": r[2], "ts": "TS" in r[5]} for r in summary],
    }


def scan(text):
    """Relaxed surface scan: parameters, per-step optimised energies and the final table."""
    scan_text = re.split(r"RELAXED SURFACE SCAN DONE", text)[0]
    steps = []
    for block in split_on(r"RELAXED SURFACE SCAN STEP\s+\d+", scan_text):
        opt = opt_cycles(block)
        energies = [c["energy"] for c in opt["cycles"] if c["energy"] is not None]
        steps.append({"step": find_last(r"RELAXED SURFACE SCAN STEP\s+(\d+)", block, int),
                      "coords": find_all(rf"^[ \t]+\*\s+(?:Bond|Angle|Dihedral)\s+\([\d,\s]+\)\s*:\s+({NUM})\s+\*", block),
                      "energy": energies[-1] if energies else None, "cycles": len(opt["cycles"]),
                      "converged": opt["converged"], "cycle_times": [c["time_s"] for c in opt["cycles"] if c["time_s"]],
                      "opt": opt})
    results = between(text, r"The Calculated Surface using the 'Actual Energy'", r"^\s*$")
    table = [[float(x) for x in line.split()] for line in results.splitlines()[1:]
             if re.fullmatch(rf"\s*(?:{NUM}\s+)+{NUM}\s*", line)]
    return {
        "parameters": find_all(r"^[ \t]+(Bond|Angle|Dihedral)\s+\(([\d,\s]+)\):\s+range=.*steps\s*=\s*(\d+)", text, str),
        "total_steps": find_last(r"There will be\s+(\d+) constrained geometry optimizations", text, int),
        "steps": steps,
        "done": "RELAXED SURFACE SCAN DONE" in text,
        "results": table,
    }


def coupled_cluster(text):
    """MP2 and coupled-cluster iterations, T1 diagnostic and final CC energies."""
    block = between(text, r"COUPLED CLUSTER ITERATIONS", r"Coupled-Cluster iterations have converged|^\s*-+\s*\n.*SUMMARY")
    rows = table_rows(block, rf"^[ \t]+(\d+)\s+(-\d+\.\d+)\s+({NUM})\s+({NUM})\s+({NUM})\s+({NUM})\s*$", (int, F, F, F, F, F))
    return {
        "mp2": find_last(rf"E\((?:SL-|L)?MP2\)\s+\.+\s+({NUM})", text),
        "iterations": [{"iter": r[0], "energy": r[1], "corr": r[2], "delta": r[3], "residual": r[4], "time_s": r[5]}
                       for r in rows],
        "residual_tol": find_last(rf"Convergence tolerance \(max\. residuum\)\s+\.+\s+({NUM})", text),
        "maxiter": find_last(r"Maximum number of iterations\s+\.+\s+(\d+)", text, int),
        "converged": "Coupled-Cluster iterations have converged" in text,
        "t1": find_last(rf"T1 diagnostic\s+\.+\s+({NUM})", text),
        "triples": find_last(rf"Triples Correction \(T\)\s+\.+\s+({NUM})", text),
        "e_ccsd": find_last(rf"E\(CCSD\)\s+\.+\s+({NUM})", text),
        "e_ccsd_t": find_last(rf"E\(CCSD\(T\)\)\s+\.+\s+({NUM})", text),
    }


#: Banner that starts the TS optimisation of a compound job.
TS_BANNER = r"\*\s+TS OPTIMIZATION\s+\*"
#: ``{(job_type, stage): regex}``: where a later stage of a compound job starts; the stage is
#: parsed from the text after the match and is absent from ``data["stages"]`` until it appears.
STAGE_START = {("neb-ts", "optts"): TS_BANNER, ("scants", "optts"): TS_BANNER}

#: ``{stage: f(text, out_path) -> dict}``: the extractor that fills ``data["stages"][stage]``.
STAGE_EXTRACTORS = {
    "opt": lambda text, out: opt_cycles(text),
    "optts": lambda text, out: opt_cycles(text),
    "freq": lambda text, out: frequencies(text),
    "neb": neb,
    "irc": lambda text, out: irc(text),
    "scan": lambda text, out: scan(text),
    "sp": lambda text, out: {},
}


def parse_output(text, spec, out_path=None):
    """Return the ``data`` dict for an output ``text`` of a job described by ``spec``."""
    text = strip_input_echo(text)
    data = common(text)
    data["stages"] = {}
    for stage in spec["stages"]:
        stage_text = text
        start = STAGE_START.get((spec["job_type"], stage))
        if start:
            parts = re.split(start, text, maxsplit=1)
            if len(parts) < 2:
                continue  # stage not reached yet
            stage_text = parts[1]
        data["stages"][stage] = STAGE_EXTRACTORS[stage](stage_text, out_path)
    if spec.get("is_cc"):
        data["cc"] = coupled_cluster(text)
    return data
