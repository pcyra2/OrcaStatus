"""Command line interface: ``orcastatus [DIR] [--watch N] ...``."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import plots
from .inputs import find_job_files, parse_input
from .outputs import parse_output
from .progress import RUNNING, assess
from .report import format_summary


def build_parser():
    """The :mod:`argparse` parser for the ``orcastatus`` command."""
    p = argparse.ArgumentParser(prog="orcastatus", description="Track and summarise an ORCA calculation.")
    p.add_argument("directory", nargs="?", default=".", help="job directory (default: current)")
    p.add_argument("-i", "--input", help="ORCA input file (default: auto-detect)")
    p.add_argument("-o", "--output", help="ORCA output file (default: <input>.out or newest ORCA log)")
    p.add_argument("-w", "--watch", type=float, metavar="N", help="refresh every N seconds while the job runs")
    p.add_argument("--no-plot", action="store_true", help="do not create plots")
    p.add_argument("--no-show", action="store_true", help="write plot files but do not open a browser")
    p.add_argument("--ascii", action="store_true", help="draw the energy plot in the terminal instead of opening a browser")
    p.add_argument("--plot-dir", help="directory for plot files (default: job directory)")
    p.add_argument("--stale", type=float, default=30, metavar="MIN",
                   help="minutes without output before a job is considered stopped (default 30)")
    p.add_argument("--json", action="store_true", help="print all parsed data as JSON")
    return p


def parse_args(argv=None):
    """Parse command-line arguments (``sys.argv[1:]`` when ``argv`` is ``None``)."""
    return build_parser().parse_args(argv)


def collect(args):
    """Parse the job: returns ``(inp, out, spec, data, state)``; data/state are None without output."""
    inp, out = find_job_files(args.directory, args.input, args.output)
    spec = parse_input(inp)
    if out is None or not out.exists():
        return inp, out, spec, None, None
    data = parse_output(out.read_text(errors="replace"), spec, out)
    return inp, out, spec, data, assess(out, spec, data, args.stale)


def show_plots(args, inp, spec, data, opened):
    """Export the figure and display it; returns True once a browser tab has been opened."""
    fig = plots.build_figure(spec, data, title=f"{inp.name} — {spec['job_type']}")
    if fig is None:
        print("\n(no energy plot for this job type)")
        return opened
    base = Path(args.plot_dir or inp.parent) / f"orcastatus_{inp.stem}"
    written, warnings = plots.export(fig, base, refresh=args.watch)
    print("\nPlots: " + ", ".join(str(w) for w in written))
    for w in warnings:
        print("  warning: " + w)
    if args.ascii or not plots.has_display():
        print("\n" + plots.ascii_figure(spec, data))
    elif not args.no_show and not opened:
        opened = plots.open_in_browser(written[0])
        if not opened:
            print("\n" + plots.ascii_figure(spec, data))
    return opened


def run_once(args, opened=False):
    """One parse/report/plot pass. Returns ``(status, opened)``."""
    inp, out, spec, data, state = collect(args)
    if data is None:  # keep watching: the job may still be queued
        if args.json:
            print(json.dumps({"input": str(inp), "output": None, "spec": spec, "data": None,
                              "state": {"status": "NO OUTPUT YET"}}, indent=1))
        else:
            print(f"Input {inp} found ({spec['job_type']}), but no ORCA output yet (queued?).")
        return RUNNING, opened
    if args.json:
        print(json.dumps({"input": str(inp), "output": str(out), "spec": spec, "data": data, "state": state},
                         indent=1, default=str))
        return state["status"], opened
    print(format_summary(spec, data, state, (inp, out)))
    if not args.no_plot:
        opened = show_plots(args, inp, spec, data, opened)
    return state["status"], opened


def main(argv=None):
    """Entry point of the ``orcastatus`` command; returns the exit code."""
    args = parse_args(argv)
    try:
        if not args.watch:
            run_once(args)
            return 0
        opened = False
        while True:
            print("\033[2J\033[H", end="")
            status, opened = run_once(args, opened)
            if status != RUNNING:
                print(f"\nJob is {status}; stopped watching.")
                return 0
            print(f"\n(refreshing every {args.watch:g} s, Ctrl-C to stop)", flush=True)
            time.sleep(args.watch)
    except FileNotFoundError as exc:
        print(f"orcastatus: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
