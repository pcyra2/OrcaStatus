import json

import pytest

from conftest import JOBS, truncated_copy
from orcastatus.cli import main


@pytest.mark.parametrize("case", sorted(p.name for p in JOBS.iterdir() if p.is_dir()))
def test_json_output(case, capsys):
    assert main([str(JOBS / case), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["spec"]["job_type"] and payload["state"]["status"]


def test_summary_and_ascii_plot(tmp_path, capsys):
    truncated_copy("scan", tmp_path, 0.5)
    assert main([str(tmp_path), "--ascii", "--no-show"]) == 0
    text = capsys.readouterr().out
    assert "RUNNING" in text and "Relaxed surface scan" in text and "Remaining (est.)" in text
    assert (tmp_path / "orcastatus_scan.html").exists()


def test_watch_stops_when_job_finished(tmp_path, capsys):
    truncated_copy("opt", tmp_path, 1.0)  # complete output
    assert main([str(tmp_path), "--watch", "1", "--no-plot"]) == 0
    assert "stopped watching" in capsys.readouterr().out


def test_missing_input(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    assert "No ORCA input" in capsys.readouterr().err


def test_queued_job_without_output(tmp_path, capsys):
    (tmp_path / "job.inp").write_text("! HF STO-3G Opt\n* xyz 0 1\nH 0 0 0\nH 0 0 0.7\n*\n")
    assert main([str(tmp_path), "--no-plot"]) == 0
    assert "no ORCA output yet" in capsys.readouterr().out



@pytest.mark.parametrize("display, flags, expect_open, expect_ascii", [
    (True, [], True, False),               # interactive: open the browser
    (True, ["--no-show"], False, False),   # files only
    (True, ["--ascii"], False, True),      # terminal plot instead of the browser
    (False, [], False, True),              # headless: ASCII fallback
])
def test_display_choice(tmp_path, capsys, monkeypatch, display, flags, expect_open, expect_ascii):
    from orcastatus import plots
    opened = []
    monkeypatch.setattr(plots, "has_display", lambda: display)
    monkeypatch.setattr(plots, "open_in_browser", lambda path: opened.append(path) or True)
    monkeypatch.setattr(plots, "export", lambda fig, base, refresh=None: ([base.with_suffix(".html")], []))
    truncated_copy("opt", tmp_path, 1.0)
    assert main([str(tmp_path)] + flags) == 0
    assert bool(opened) == expect_open
    assert ("Optimisation: energy  [" in capsys.readouterr().out) == expect_ascii
