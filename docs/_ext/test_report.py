"""Sphinx extension: turn the pytest/coverage results into a docs page and a coverage badge.

``make -C docs report`` (or the docs CI workflow) runs the tests and writes, under ``docs/_generated/``:

- ``junit.xml``: pytest results (``--junitxml``)
- ``coverage.json``: coverage summary (``--cov-report=json``)
- ``html/coverage/``: the full line-by-line coverage report (``--cov-report=html``)

When the build starts, this extension writes ``_generated/test-report.md`` (included by ``testing.md``)
and ``_generated/html/coverage-badge.json``, a shields.io endpoint badge. ``_generated/html`` is
added to ``html_extra_path``, so the badge and the HTML coverage report are published at the site
root. Without test results, the page says how to produce them, and the build does not fail.
"""
import json
import os
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

GENERATED = "_generated"


def _badge_colour(percent):
    for limit, colour in ((90, "brightgreen"), (80, "green"), (70, "yellowgreen"), (60, "yellow"), (50, "orange")):
        if percent >= limit:
            return colour
    return "red"


def _test_section(junit_path):
    """Markdown for the pytest results in ``junit_path``."""
    root = ET.parse(junit_path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    per_module = defaultdict(lambda: {"tests": 0, "failed": 0, "skipped": 0})
    failed_names, duration, stamp = [], 0.0, None
    for suite in suites:
        duration += float(suite.get("time", 0))
        stamp = stamp or suite.get("timestamp")
        for case in suite.iter("testcase"):
            module = case.get("classname", "?").rsplit(".", 1)[-1]
            row = per_module[module]
            row["tests"] += 1
            if case.find("failure") is not None or case.find("error") is not None:
                row["failed"] += 1
                failed_names.append(f"{case.get('classname')}::{case.get('name')}")
            elif case.find("skipped") is not None:
                row["skipped"] += 1
    total = sum(r["tests"] for r in per_module.values())
    failed = sum(r["failed"] for r in per_module.values())
    skipped = sum(r["skipped"] for r in per_module.values())
    passed = total - failed - skipped
    status = "all passed" if not failed else f"**{failed} FAILED**"
    lines = ["## Test results", "",
             f"**{total} tests: {passed} passed, {failed} failed, {skipped} skipped** ({status}), "
             f"run time {duration:.1f} s.", "",
             "| Test module | Tests | Passed | Failed | Skipped |", "|---|---:|---:|---:|---:|"]
    for module in sorted(per_module):
        r = per_module[module]
        lines.append(f"| `{module}` | {r['tests']} | {r['tests'] - r['failed'] - r['skipped']} "
                     f"| {r['failed']} | {r['skipped']} |")
    if failed_names:
        lines += ["", "Failing tests:", ""] + [f"- `{n}`" for n in failed_names]
    return lines, stamp


def _coverage_section(cov_path, html_report):
    """Markdown for the coverage summary in ``cov_path``, and the total percentage."""
    cov = json.loads(Path(cov_path).read_text())
    totals = cov["totals"]
    percent = totals["percent_covered"]
    lines = ["## Coverage", "",
             f"**Total: {percent:.0f}%** ({totals['covered_lines']} of {totals['num_statements']} "
             "statements in `orcastatus` run by the tests).", "",
             "| Module | Statements | Missing | Coverage |", "|---|---:|---:|---:|"]
    for name in sorted(cov["files"]):
        s = cov["files"][name]["summary"]
        lines.append(f"| `{name}` | {s['num_statements']} | {s['missing_lines']} | {s['percent_covered']:.0f}% |")
    if html_report:
        lines += ["", '<p><a href="coverage/index.html">Full line-by-line coverage report</a> '
                  "(highlights every line the tests do not reach).</p>"]
    return lines, percent


def write_report(app, config):
    """``config-inited`` handler: write the report page and badge, and publish ``_generated/html``."""
    gen = Path(app.confdir) / GENERATED
    extra = gen / "html"
    extra.mkdir(parents=True, exist_ok=True)
    config.html_extra_path = list(config.html_extra_path) + [str(extra.relative_to(app.confdir))]

    junit, cov = gen / "junit.xml", gen / "coverage.json"
    lines = []
    if junit.exists() or cov.exists():
        stamp = None
        if junit.exists():
            test_lines, stamp = _test_section(junit)
            lines += test_lines + [""]
        if cov.exists():
            cov_lines, percent = _coverage_section(cov, (extra / "coverage" / "index.html").exists())
            lines += cov_lines
            badge = {"schemaVersion": 1, "label": "coverage", "message": f"{percent:.0f}%",
                     "color": _badge_colour(percent)}
            (extra / "coverage-badge.json").write_text(json.dumps(badge))
        commit = os.environ.get("GITHUB_SHA")
        source = f"commit `{commit[:12]}`" if commit else "a local checkout"
        when = f" on {stamp[:16].replace('T', ' ')} UTC" if stamp else ""
        lines = [":::{note}", f"These results come from the test run of this docs build ({source}{when}).",
                 ":::", ""] + lines
    else:
        lines = [":::{note}",
                 "This build has no test results. Run `make -C docs report` before building the docs "
                 "to include them. The published site always includes them.", ":::"]
    (gen / "test-report.md").write_text("\n".join(lines) + "\n")


def setup(app):
    # Before Sphinx validates html_extra_path (priority 800), so the folder exists by then.
    app.connect("config-inited", write_report, priority=400)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
