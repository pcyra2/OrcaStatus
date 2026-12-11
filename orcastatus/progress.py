"""Job status, elapsed time and estimated time to completion.

All iterative estimates share :func:`iterations_to_converge`, which extrapolates a
log-linear fit of a convergence measure (e.g. max gradient / tolerance) towards
its target.
"""
import math
import os
import time
from datetime import datetime
from pathlib import Path
from statistics import fmean, linear_regression

#: The five job states returned by :func:`job_status` (``state["status"]``).
RUNNING, COMPLETED, NOT_CONVERGED, FAILED, STOPPED = (
    "RUNNING", "COMPLETED", "COMPLETED (NOT CONVERGED)", "FAILED", "STOPPED/KILLED")


def orca_process_running(directory):
    """True if a visible ``orca`` process has ``directory`` as working directory (Linux /proc)."""
    directory = os.path.realpath(directory)
    for pid in filter(str.isdigit, os.listdir("/proc") if os.path.isdir("/proc") else []):
        try:
            with open(f"/proc/{pid}/comm") as fh:
                if not fh.read().startswith("orca"):
                    continue
            if os.path.realpath(os.readlink(f"/proc/{pid}/cwd")) == directory:
                return True
        except OSError:
            continue
    return False


def _not_converged(data):
    stages = data["stages"]
    return (any(s.get("maxiter_reached") for s in stages.values())
            or stages.get("neb", {}).get("failed")
            or "SCF NOT CONVERGED" in " ".join(data["errors"]))


def job_status(out_path, data, stale_minutes=30, now=None):
    """Classify the job as RUNNING, COMPLETED, COMPLETED (NOT CONVERGED), FAILED or STOPPED/KILLED."""
    if data["terminated"]:
        return NOT_CONVERGED if _not_converged(data) else COMPLETED
    if orca_process_running(Path(out_path).parent):
        return RUNNING
    if data["errors"]:
        return FAILED
    age = (now or time.time()) - os.path.getmtime(out_path)
    return RUNNING if age < stale_minutes * 60 else STOPPED


def elapsed_seconds(data, out_path, inp_path=None, status=RUNNING, now=None):
    """Wall time since the job started: ``(seconds, approximate)``."""
    if data.get("run_time_s") is not None:
        return data["run_time_s"], False
    end = (now or time.time()) if status == RUNNING else os.path.getmtime(out_path)
    if data.get("start_time"):
        try:
            start = datetime.strptime(data["start_time"], "%a %b %d %H:%M:%S %Y").timestamp()
            return max(end - start, 0.0), False
        except ValueError:
            pass
    ref = inp_path if inp_path and os.path.exists(inp_path) else out_path
    return max(end - os.path.getmtime(ref), 0.0), True


def iterations_to_converge(values, target=1.0, max_left=None, window=5):
    """Estimate further iterations until ``values`` drop below ``target``.

    Fits log10(value/target) against iteration over the last ``window`` points.
    Returns 0 if already converged, ``None`` if there are too few points or the
    trend is not downwards; the result is capped at ``max_left``.
    """
    pts = [(i, math.log10(v / target)) for i, v in enumerate(values) if v and v > 0][-window:]
    if not pts:
        return None
    if pts[-1][1] <= 0:
        return 0
    if len(pts) < 3:
        return None
    slope, _ = linear_regression([p[0] for p in pts], [p[1] for p in pts])
    if slope >= 0:
        return None
    n = math.ceil(pts[-1][1] / -slope)
    return min(n, max_left) if max_left is not None else n


def _estimate(done, left, sec_per_unit, max_left=None, note=""):
    """Bundle an estimate: progress fraction, remaining seconds (or an upper bound)."""
    est = {"done": done, "left": left, "sec_per_unit": sec_per_unit, "note": note,
           "remaining_s": None, "upper_bound_s": None, "progress": None}
    if left is not None:
        est["progress"] = done / (done + left) if done + left else 1.0
        if sec_per_unit:
            est["remaining_s"] = left * sec_per_unit
    if max_left is not None and sec_per_unit:
        est["upper_bound_s"] = max_left * sec_per_unit
    return est


def _mean_recent(values, n=5):
    values = [v for v in values if v]
    return fmean(values[-n:]) if values else None


def opt_metric(cycle):
    """Worst ratio value/tolerance over the convergence criteria of one opt cycle."""
    ratios = [abs(c["value"]) / c["tol"] for c in cycle["criteria"].values() if c["tol"]]
    return max(ratios) if ratios else None


def estimate_opt(opt, elapsed_s):
    """Estimate for a geometry optimisation from the worst value/tolerance ratio per cycle (:func:`opt_metric`)."""
    done_cycles = [c for c in opt["cycles"] if c["criteria"]]
    done = len(done_cycles)
    max_left = (opt["maxiter"] - done) if opt["maxiter"] else None
    if opt["converged"]:
        return _estimate(done, 0, None)
    sec = _mean_recent([c["time_s"] for c in opt["cycles"]]) or (elapsed_s / max(len(opt["cycles"]), 1))
    left = iterations_to_converge([opt_metric(c) for c in done_cycles], 1.0, max_left)
    return _estimate(done, left, sec, max_left, "geometry cycles")


def estimate_scf(data, elapsed_s):
    """Estimate for the current SCF from ``|ΔE|`` against ``TolE``."""
    rows = data["scf"]
    done = len(rows)
    max_left = (data["scf_maxiter"] - done) if data["scf_maxiter"] else None
    left = iterations_to_converge([abs(r[2]) for r in rows], data["scf_tole"] or 1e-6, max_left)
    return _estimate(done, left, _mean_recent([r[3] for r in rows]) or elapsed_s / max(done, 1), max_left,
                     "SCF iterations")


def estimate_cc(cc, elapsed_s):
    """Estimate for the coupled-cluster iterations from the residual; the (T) step is not included."""
    it = cc["iterations"]
    done = len(it)
    max_left = (cc["maxiter"] - done) if cc["maxiter"] else None
    left = 0 if cc["converged"] else iterations_to_converge([r["residual"] for r in it], cc["residual_tol"] or 1e-5, max_left)
    return _estimate(done, left, _mean_recent([r["time_s"] for r in it]), max_left,
                     "CC iterations; (T) correction not included")


def estimate_sp(spec, data, elapsed_s):
    """Estimate for a single point: CC iterations once they have started, otherwise the SCF."""
    cc = data.get("cc")
    if cc and cc["iterations"]:
        return estimate_cc(cc, elapsed_s)
    est = estimate_scf(data, elapsed_s)
    if spec["is_cc"]:
        est["note"] += "; correlation (MP2/CC) step to follow, not included"
    return est


def estimate_neb(neb, elapsed_s):
    """Estimate for a NEB from ``max|Fp|`` (and ``max|F(CI)|`` once the climbing image is on)."""
    it = neb["iterations"]
    done = len(it)
    thr = neb["threshold_max_fp"] or 0.005
    metric = [max(r["max_fp"] / thr, (r["max_fci"] / (thr / 10)) if r["max_fci"] else 0) for r in it]
    max_left = (neb["maxiter"] - done) if neb["maxiter"] else None
    left = 0 if neb["converged"] else iterations_to_converge(metric, 1.0, max_left)
    return _estimate(done, left, elapsed_s / max(done, 1), max_left, "NEB iterations")


def estimate_irc(irc, elapsed_s):
    """Estimate for an IRC from ``max|G|`` of the current branch.

    When both directions are requested and the backward branch has not started, it is assumed to
    take as many steps as the forward one.
    """
    fwd, bwd = irc["forward"], irc["backward"]
    current = bwd or fwd
    done = len(fwd) + len(bwd)
    both = "backward" in (irc["direction"] or "").lower() and "forward" in (irc["direction"] or "").lower()
    pending = both and not bwd  # backward branch still to come
    max_left = (irc["maxiter"] - len(current)) + (irc["maxiter"] if pending else 0) if irc["maxiter"] else None
    left = iterations_to_converge([s["max_g"] for s in current], irc["threshold_max_g"] or 2e-3, max_left)
    if left is None and bwd:
        left = max(len(fwd) - len(bwd), 1)  # gradient still rising near the TS: mirror the forward branch
    if left is not None and pending:
        left += len(fwd) + left  # assume the backward branch costs as much as the forward one
    return _estimate(done, left, elapsed_s / max(done, 1), max_left, "IRC steps")


def estimate_scan(scan, elapsed_s):
    """Estimate for a relaxed scan: steps left times the mean step time, plus the current step."""
    steps, total = scan["steps"], scan["total_steps"]
    if scan["done"] or not steps or not total:
        return _estimate(len(steps), 0 if scan["done"] else None, None)
    finished = steps[:-1]
    step_times = [sum(s["cycle_times"]) for s in finished if s["cycle_times"]]
    sec_per_step = fmean(step_times) if step_times else elapsed_s / len(steps)
    current = estimate_opt(steps[-1]["opt"], elapsed_s)
    current_s = current["remaining_s"] if current["remaining_s"] is not None else sec_per_step / 2
    est = _estimate(len(finished), total - len(finished), sec_per_step, None, "scan steps")
    est["remaining_s"] = (total - len(steps)) * sec_per_step + current_s
    return est


def estimate(spec, data, elapsed_s):
    """Estimate for the stage currently running, with notes on later stages."""
    stages = data["stages"]
    job, order = spec["job_type"], spec["stages"]
    running = [s for s in order if s in stages and s != "freq"][-1:] or ["sp"]
    stage = running[0]
    if stage in ("opt", "optts"):
        est = estimate_opt(stages[stage], elapsed_s)
        if job in ("neb-ts", "scants"):
            est["note"] = "TS optimisation " + est["note"]
    elif stage == "neb":
        est = estimate_neb(stages["neb"], elapsed_s)
    elif stage == "irc":
        est = estimate_irc(stages["irc"], elapsed_s)
    elif stage == "scan":
        est = estimate_scan(stages["scan"], elapsed_s)
    else:
        est = estimate_sp(spec, data, elapsed_s)
    later = order[order.index(stage) + 1:] if stage in order else []
    if later:
        est["note"] += f"; + {', '.join(later)} stage(s) not included"
    if stage in ("opt", "optts") and stages[stage]["converged"] and "freq" in order:
        est["note"] = "optimisation converged; frequency calculation running (not estimated)"
        est["remaining_s"] = None
    est["stage"] = stage
    return est


def assess(out_path, spec, data, stale_minutes=30, now=None):
    """Return ``{"status", "elapsed_s", "elapsed_approx", "eta"}`` for the job."""
    now = now or time.time()
    status = job_status(out_path, data, stale_minutes, now)
    elapsed, approx = elapsed_seconds(data, out_path, spec.get("input"), status, now)
    eta = None
    if status == RUNNING:
        eta = estimate(spec, data, elapsed)
        if eta["remaining_s"] is not None:
            eta["finish"] = datetime.fromtimestamp(now + eta["remaining_s"]).strftime("%a %d %b %H:%M")
    return {"status": status, "elapsed_s": elapsed, "elapsed_approx": approx, "eta": eta}
