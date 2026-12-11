import pytest

from conftest import load
from orcastatus.outputs import parse_output
from orcastatus.textparse import between, find_all, find_last, split_on, strip_input_echo, table_rows


def test_textparse_helpers():
    text = "A 1\nB 2.5\nA 3\n|  1> ! Opt converged\nEND"
    assert find_all(r"A (\d+)", text, int) == [1, 3]
    assert find_last(r"B (\S+)", text) == 2.5
    assert find_last(r"C (\d+)", text, default=-1) == -1
    assert split_on(r"^A", text)[1].startswith("A 3")
    assert table_rows(text, r"^(\w) (\S+)$", (str, float)) == [("A", 1.0), ("B", 2.5), ("A", 3.0)]
    assert "converged" not in strip_input_echo(text)
    assert between(text, r"^B", r"^A").strip() == "B 2.5"


def test_sp_dft():
    data = load("sp_dft")[3]
    assert data["final_energy"] == pytest.approx(-284.072893743084)
    assert (data["n_atoms"], data["n_basis"], data["n_electrons"]) == (10, 95, 40)
    assert data["scf_runs"] == 1 and data["scf"][-1][0] == 8 and data["scf_converged"]
    assert data["homo"] < data["lumo"] and data["gap_ev"] == pytest.approx(6.629, abs=1e-3)
    assert data["terminated"] and data["version"].startswith("6.")
    assert data["errors"] == []


def test_sp_dlpno():
    cc = load("sp_dlpno")[3]["cc"]
    assert cc["converged"] and len(cc["iterations"]) == 9
    assert cc["e_ccsd_t"] == pytest.approx(-76.241034732)
    assert cc["t1"] == pytest.approx(0.005862289) and cc["triples"] < 0
    assert cc["residual_tol"] == 1e-5


def test_opt():
    opt = load("opt")[3]["stages"]["opt"]
    assert len(opt["cycles"]) == 13 and opt["converged"] and opt["maxiter"] == 50
    assert len(opt["cycles"][0]["criteria"]) == 4 and len(opt["cycles"][1]["criteria"]) == 5
    assert all(c["ok"] for c in opt["cycles"][-1]["criteria"].values())
    assert opt["cycles"][0]["time_s"] > 0


def test_freq_only_and_opt_freq():
    for case in ("freq_only", "freq"):
        freq = load(case)[3]["stages"]["freq"]
        assert len(freq["frequencies"]) == 3 and freq["imaginary"] == []
        assert freq["gibbs"] < 0 < freq["zpe"]


def test_optts_freq():
    st = load("optts_freq")[3]["stages"]
    assert st["optts"]["converged"]
    assert all(c["ts_eigenvalue"] < 0 for c in st["optts"]["cycles"])
    assert len(st["freq"]["imaginary"]) == 1 and st["freq"]["imaginary"][0] < -500
    assert st["freq"]["gibbs"] == pytest.approx(-93.23454066)


def test_scan():
    scan = load("scan")[3]["stages"]["scan"]
    assert scan["total_steps"] == 13 and len(scan["steps"]) == 13 and scan["done"]
    assert [s["coords"][0] for s in scan["steps"]][:3] == [0.0, 15.0, 30.0]
    assert len(scan["results"]) == 13
    assert scan["results"][-1][1] == pytest.approx(scan["steps"][-1]["energy"], abs=1e-6)


def test_failed():
    data = load("failed")[3]
    assert not data["terminated"]
    assert any("Hessian file is required" in e for e in data["errors"])


def test_harmless_messages_ignored():
    spec = {"stages": ["sp"], "job_type": "sp", "is_cc": False}
    data = parse_output("The lambda equations have not converged\n|  1> # aborting the run\n", spec)
    assert data["errors"] == []


def test_neb_ci():
    neb = load("neb_ci")[3]["stages"]["neb"]
    assert neb["converged"] and not neb["failed"] and neb["images"] == 12
    assert neb["ci_image"] == 5 and len(neb["path"]) == 12
    assert max(p["de_kcal"] for p in neb["path"]) == pytest.approx(72.69, abs=0.01)
    assert neb["profile"]["source"] == "neb.final.interp" and len(neb["profile"]["energy"]) == 12
    assert any(r["max_fci"] for r in neb["iterations"])  # climbing-image table layout parsed


def test_neb_ts():
    st = load("neb_ts")[3]["stages"]
    assert st["neb"]["converged"] and st["optts"]["converged"]
    assert len(st["freq"]["imaginary"]) == 1


def test_irc():
    irc = load("irc")[3]["stages"]["irc"]
    assert irc["converged_directions"] == 2 and irc["maxiter"] == 40
    assert irc["forward"] and irc["backward"]
    assert sum(p["ts"] for p in irc["path"]) == 1
    assert irc["forward"][0]["step"] == 0 and irc["threshold_max_g"] == 0.002


def test_scants():
    st = load("scants")[3]["stages"]
    assert st["scan"]["done"] and st["scan"]["total_steps"] == 9
    assert st["optts"]["converged"] and st["optts"]["cycles"][0]["neg_eigenvalues"] == 1
