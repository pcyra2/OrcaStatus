import pytest

from conftest import load, truncated_copy
from orcastatus import parse_input, parse_output
from orcastatus.progress import (COMPLETED, FAILED, RUNNING, STOPPED, assess, iterations_to_converge)


def test_iterations_to_converge():
    assert iterations_to_converge([1000, 100, 10], 1.0) == 1          # one decade per step
    assert iterations_to_converge([1e4, 1e3, 1e2, 1e1], 1.0) == 1
    assert iterations_to_converge([0.5, 0.1], 1.0) == 0               # already converged
    assert iterations_to_converge([10, 100, 1000], 1.0) is None       # diverging
    assert iterations_to_converge([100, 10], 1.0) is None             # too few points
    assert iterations_to_converge([1e9, 1e8, 1e7], 1.0, max_left=3) == 3  # capped
    assert iterations_to_converge([], 1.0) is None


@pytest.mark.parametrize("case", ["sp_dft", "sp_dlpno", "opt", "freq", "freq_only", "optts_freq",
                                  "neb_ci", "neb_ts", "irc", "scan"])
def test_finished_jobs_are_completed(case):
    inp, out, spec, data = load(case)
    state = assess(out, spec, data)
    assert state["status"] == COMPLETED
    assert state["eta"] is None and state["elapsed_s"] > 0


@pytest.mark.parametrize("case", ["failed", "scants"])
def test_failed_jobs(case):
    inp, out, spec, data = load(case)
    state = assess(out, spec, data)
    assert state["status"] in (FAILED, COMPLETED)
    if case == "failed":
        assert state["status"] == FAILED
        assert any("Hessian" in e for e in data["errors"])


@pytest.mark.parametrize("case, fraction", [("opt", 0.5), ("scan", 0.5), ("neb_ci", 0.6), ("irc", 0.85),
                                            ("sp_dlpno", 0.79), ("optts_freq", 0.45), ("neb_ts", 0.8)])
def test_running_job_has_estimate(tmp_path, case, fraction):
    inp, out = truncated_copy(case, tmp_path, fraction)
    spec = parse_input(inp)
    data = parse_output(out.read_text(), spec, out)
    state = assess(out, spec, data)
    assert state["status"] == RUNNING
    eta = state["eta"]
    assert eta is not None and eta["stage"] in spec["stages"] + ["sp"]
    assert eta["remaining_s"] is not None or eta["upper_bound_s"] is not None or eta["note"]


def test_old_truncated_job_is_stopped(tmp_path):
    inp, out = truncated_copy("opt", tmp_path, 0.5, age_s=7200)
    spec = parse_input(inp)
    state = assess(out, spec, parse_output(out.read_text(), spec, out))
    assert state["status"] == STOPPED and state["eta"] is None
