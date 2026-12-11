import pytest

from conftest import load
from orcastatus import plots

PLOTTED = ["sp_dft", "sp_dlpno", "opt", "freq", "optts_freq", "neb_ci", "neb_ts", "irc", "scan", "scants"]


@pytest.mark.parametrize("case", PLOTTED)
def test_build_figure(case):
    inp, out, spec, data = load(case)
    fig = plots.build_figure(spec, data)
    assert fig is not None and len(fig.data) > 0
    assert plots.ascii_figure(spec, data).count("\n") > 10


@pytest.mark.parametrize("case", ["freq_only", "failed"])
def test_no_figure_without_energies(case):
    inp, out, spec, data = load(case)
    assert plots.build_figure(spec, data) is None


def test_ascii_plot_shape():
    text = plots.ascii_plot([0, 1, 2], [0.0, 1.0, 4.0], width=20, height=5, title="t", xlabel="x", ylabel="y")
    lines = text.splitlines()
    assert len(lines) == 1 + 5 + 2
    assert lines[1].endswith("*") and lines[5].split("|")[1].startswith("*")
    assert plots.ascii_plot([], []) == ""


def test_export(tmp_path):
    inp, out, spec, data = load("opt")
    fig = plots.build_figure(spec, data)
    written, warnings = plots.export(fig, tmp_path / "orcastatus_opt", refresh=10)
    html = (tmp_path / "orcastatus_opt.html").read_text()
    assert 'http-equiv="refresh" content="10"' in html
    if warnings:
        pytest.skip("PNG/PDF export unavailable: " + warnings[0])
    assert {p.suffix for p in written} == {".html", ".png", ".pdf"}
