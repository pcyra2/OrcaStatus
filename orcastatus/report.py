"""Plain-text summary of a job."""
from .plots import HARTREE_TO_KCAL

#: Human-readable name for each ``spec["job_type"]``.
JOB_NAMES = {"sp": "Single point", "opt": "Geometry optimisation", "optts": "TS optimisation",
             "freq": "Frequencies", "neb": "NEB", "neb-ts": "NEB-TS", "irc": "IRC",
             "scan": "Relaxed surface scan", "scants": "Scan + TS optimisation"}


def hms(seconds):
    """Format seconds as ``[Nd ]HH:MM:SS`` (``"unknown"`` for ``None``)."""
    if seconds is None:
        return "unknown"
    seconds = int(round(seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    return (f"{d}d " if d else "") + f"{h:02d}:{m:02d}:{s:02d}"


def _bar(frac, width=30):
    n = round(max(0.0, min(frac, 1.0)) * width)
    return "[" + "#" * n + "-" * (width - n) + f"] {frac * 100:5.1f}%"


def _section(title, rows):
    rows = [(k, v) for k, v in rows if v not in (None, "", [])]
    if not rows:
        return []
    width = max(len(k) for k, _ in rows)
    return [f"\n== {title} " + "=" * max(0, 60 - len(title)), *(f"  {k:<{width}} : {v}" for k, v in rows)]


def _e(value, unit="Eh"):
    return f"{value:.8f} {unit}" if value is not None else None


def opt_lines(opt, label):
    """Summary lines for an opt/optts stage: cycle count, energy and the last convergence table."""
    cycles = opt["cycles"]
    if not cycles:
        return [f"\n== {label}: no cycles yet"]
    last_done = next((c for c in reversed(cycles) if c["criteria"]), None)
    rows = [("Cycle", f"{len(cycles)} / {opt['maxiter'] or '?'}"),
            ("Converged", "YES" if opt["converged"] else "MAX CYCLES REACHED" if opt["maxiter_reached"] else "not yet"),
            ("Current energy", _e(next((c["energy"] for c in reversed(cycles) if c["energy"]), None))),
            ("ΔE since cycle 1", f"{(cycles[-1]['energy'] - cycles[0]['energy']) * HARTREE_TO_KCAL:.3f} kcal/mol"
             if cycles[-1]["energy"] and cycles[0]["energy"] else None)]
    ts = next((c for c in reversed(cycles) if c["ts_eigenvalue"] is not None), None)
    if ts:
        rows.append(("TS mode eigenvalue", f"{ts['ts_eigenvalue']:.5f} ({ts['neg_eigenvalues']} negative)"))
    lines = _section(label, rows)
    if last_done:
        lines.append(f"  Convergence (cycle {last_done['cycle']}):")
        for name, c in last_done["criteria"].items():
            lines.append(f"    {name:<14} {c['value']:>14.8f}  tol {c['tol']:.2e}  {'YES' if c['ok'] else 'no'}")
    return lines


def freq_lines(freq):
    """Summary lines for a freq stage: modes, imaginary frequencies and thermochemistry."""
    if not freq:
        return []
    imag = ", ".join(f"{f:.1f}" for f in freq["imaginary"]) or "none"
    return _section(f"Frequencies / thermochemistry ({freq['temperature']} K)", [
        ("Modes", f"{len(freq['frequencies'])} (lowest {min(freq['frequencies']):.1f} cm-1)"),
        ("Imaginary modes", imag),
        ("Zero point energy", _e(freq["zpe"])), ("Total enthalpy", _e(freq["enthalpy"])),
        ("Entropy correction", _e(freq["entropy_corr"])), ("Gibbs free energy", _e(freq["gibbs"])),
        ("G - E(el)", _e(freq["g_minus_eel"]))])


def neb_lines(neb):
    """Summary lines for a NEB stage: iteration, forces, climbing image and barrier."""
    it = neb["iterations"][-1] if neb["iterations"] else None
    barrier = max((p["de_kcal"] for p in neb["path"]), default=None)
    if barrier is None and neb["profile"]:
        barrier = max(neb["profile"]["energy"]) * HARTREE_TO_KCAL
    status = "YES" if neb["converged"] else "FAILED (max iterations)" if neb["failed"] else "not yet"
    return _section("NEB", [
        ("Images", neb["images"]), ("Iteration", f"{it['iteration']} / {neb['maxiter']}" if it else "starting"),
        ("Highest image / CI", (neb["ci_image"] if neb["ci_image"] is not None else it["image"]) if it else None),
        ("max|Fp| / RMS(Fp)", f"{it['max_fp']:.6f} / {it['rms_fp']:.6f}  (thr {neb['threshold_max_fp']})" if it else None),
        ("Barrier (path max)", f"{barrier:.2f} kcal/mol" if barrier is not None else None),
        ("Converged", status)])


def irc_lines(irc):
    """Summary lines for an IRC stage: steps per branch and end points relative to the TS."""
    rows = [("Direction", irc["direction"]), ("Forward steps", len(irc["forward"])),
            ("Backward steps", len(irc["backward"])), ("Converged branches", irc["converged_directions"])]
    if irc["path"]:
        ends = irc["path"][0], irc["path"][-1]
        ts = next((p for p in irc["path"] if p["ts"]), None)
        if ts:
            rows += [("TS energy", _e(ts["energy"])),
                     ("Endpoints vs TS", " / ".join(f"{(e['energy'] - ts['energy']) * HARTREE_TO_KCAL:.2f}" for e in ends)
                      + " kcal/mol")]
    return _section("IRC", rows)


def scan_lines(scan):
    """Summary lines for a scan stage, including the table of finished steps."""
    done = [s for s in scan["steps"] if s["energy"] is not None]
    lines = _section("Relaxed surface scan", [
        ("Parameters", "; ".join(f"{p[0]} ({p[1].strip()}) x{p[2]}" for p in scan["parameters"])),
        ("Step", f"{len(scan['steps'])} / {scan['total_steps']}"), ("Finished", "YES" if scan["done"] else "no")])
    if done:
        e0 = min(s["energy"] for s in done)
        lines.append("  step  coordinate(s)        E (Eh)            ΔE (kcal/mol)")
        for s in done:
            coords = ", ".join(f"{c:.3f}" for c in s["coords"])
            lines.append(f"  {s['step']:>4}  {coords:<18} {s['energy']:.8f}  {(s['energy'] - e0) * HARTREE_TO_KCAL:8.2f}")
    return lines


def cc_lines(cc):
    """Summary lines for ``data["cc"]``: MP2, CC iterations, T1 diagnostic and (T)."""
    last = cc["iterations"][-1] if cc["iterations"] else None
    return _section("Correlated method", [
        ("E(MP2) correlation", _e(cc["mp2"])),
        ("CC iterations", f"{len(cc['iterations'])} (residual {last['residual']:.2e}, tol {cc['residual_tol']})" if last else None),
        ("T1 diagnostic", f"{cc['t1']:.5f}" + ("  (> 0.02: multireference character?)" if cc["t1"] and cc["t1"] > 0.02 else "")
         if cc["t1"] is not None else None),
        ("E(CCSD)", _e(cc["e_ccsd"])), ("Triples (T)", _e(cc["triples"])), ("E(CCSD(T))", _e(cc["e_ccsd_t"]))])


#: ``{stage: f(stage_data) -> list[str]}``: the summary section for each stage.
STAGE_LINES = {"opt": lambda s: opt_lines(s, "Geometry optimisation"),
               "optts": lambda s: opt_lines(s, "TS optimisation"),
               "freq": freq_lines, "neb": neb_lines, "irc": irc_lines, "scan": scan_lines, "sp": lambda s: []}


def format_summary(spec, data, state, files=None):
    """Return the full text summary."""
    lines = [f"ORCA job status — {files[1] if files else spec['input']}"]
    lines += _section("Job", [
        ("Input", spec["input"]),
        ("Type", f"{JOB_NAMES.get(spec['job_type'], spec['job_type'])}  (stages: {', '.join(spec['stages'])})"),
        ("Method line", spec["method"]),
        ("ORCA", f"{data['version']} on {data['host']}" if data["version"] else None),
        ("Processes", data["mpi_procs"] or spec["nprocs"]),
        ("Charge / mult", f"{data['charge'] if data['charge'] is not None else spec['charge']} / "
                          f"{data['mult'] if data['mult'] is not None else spec['mult']}"),
        ("Atoms / basis fns", f"{data['n_atoms']} / {data['n_basis']}" if data["n_atoms"] else None),
        ("Electrons", data["n_electrons"])])

    eta = state["eta"]
    rows = [("State", state["status"]), ("Started", data["start_time"]),
            ("Elapsed", hms(state["elapsed_s"]) + (" (approx.)" if state["elapsed_approx"] else ""))]
    if eta:
        if eta["progress"] is not None:
            rows.append(("Progress", f"{_bar(eta['progress'])}  {eta['done']} {eta['note'].split(';')[0]} done"))
        rows.append(("Remaining (est.)", hms(eta["remaining_s"]) + (f"  -> ~{eta['finish']}" if eta.get("finish") else "")))
        if eta["remaining_s"] is None and eta["upper_bound_s"]:
            rows.append(("Upper bound", f"{hms(eta['upper_bound_s'])} (if MaxIter is reached)"))
        rows.append(("Note", eta["note"]))
    lines += _section("Status", rows)

    scf = data["scf"]
    lines += _section("Energies", [
        ("Final single point", _e(data["final_energy"])),
        ("Current SCF", f"{scf[-1][1]:.8f} Eh (iter {scf[-1][0]}, ΔE {scf[-1][2]:.1e})" if scf and not data["terminated"] else None),
        ("HOMO / LUMO", f"{data['homo']:.5f} / {data['lumo']:.5f} Eh  (gap {data['gap_ev']:.3f} eV)" if "homo" in data else None),
        ("<S**2>", data["s2"]), ("Dipole", f"{data['dipole_debye']:.4f} D" if data["dipole_debye"] is not None else None)])

    for stage in spec["stages"]:
        if stage in data["stages"]:
            lines += STAGE_LINES[stage](data["stages"][stage])
    if data.get("cc"):
        lines += cc_lines(data["cc"])
    lines += _section("Problems", [(f"error {i + 1}", e) for i, e in enumerate(data["errors"][:8])])
    return "\n".join(lines)
