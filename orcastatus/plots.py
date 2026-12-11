"""Energy plots with plotly (HTML/PNG/PDF), opened interactively or drawn as ASCII."""
import os
import sys
import webbrowser
from pathlib import Path

#: Conversion factor from Hartree to kcal/mol.
HARTREE_TO_KCAL = 627.5095


def _rel_kcal(energies, ref=None):
    ref = energies[0] if ref is None else ref
    return [(e - ref) * HARTREE_TO_KCAL for e in energies]


def _panel(title, xlabel, ylabel, traces, log=False, hline=None):
    """One subplot: ``traces`` is a list of ``(name, x, y)``."""
    return {"title": title, "xlabel": xlabel, "ylabel": ylabel, "traces": traces, "log": log, "hline": hline}


# ---- panels per stage (reused by several job types) -------------------------------------------
def scf_panels(data):
    """Panels for the current SCF: energy and ``|ΔE|`` (log scale) against iteration."""
    rows = data["scf"]
    if not rows:
        return []
    it = [r[0] for r in rows]
    return [_panel("SCF energy (current SCF)", "SCF iteration", "E (Eh)", [("E(SCF)", it, [r[1] for r in rows])]),
            _panel("SCF |ΔE|", "SCF iteration", "|ΔE| (Eh)", [("|ΔE|", it, [abs(r[2]) or 1e-16 for r in rows])],
                   log=True, hline=data["scf_tole"])]


def cc_panels(cc):
    """Panels for the CC iterations: correlation energy and residual (log scale)."""
    it = cc["iterations"]
    if not it:
        return []
    x = [r["iter"] for r in it]
    return [_panel("Coupled-cluster correlation energy", "CC iteration", "E(corr) (Eh)", [("E(corr)", x, [r["corr"] for r in it])]),
            _panel("CC residual", "CC iteration", "residual", [("residual", x, [r["residual"] for r in it])],
                   log=True, hline=cc["residual_tol"])]


def opt_panels(opt, label="Optimisation"):
    """Panels for an optimisation: relative energy, value/tolerance per criterion and the TS-mode eigenvalue."""
    cycles = [c for c in opt["cycles"] if c["energy"] is not None]
    if not cycles:
        return []
    x = [c["cycle"] for c in cycles]
    panels = [_panel(f"{label}: energy", "cycle", "ΔE (kcal/mol)", [("ΔE", x, _rel_kcal([c["energy"] for c in cycles]))])]
    names = ["Energy change", "RMS gradient", "MAX gradient", "RMS step", "MAX step"]
    crit = [(n, [c["cycle"] for c in opt["cycles"] if n in c["criteria"]],
             [abs(c["criteria"][n]["value"]) / c["criteria"][n]["tol"] for c in opt["cycles"] if n in c["criteria"]])
            for n in names]
    crit = [t for t in crit if t[1]]
    if crit:
        panels.append(_panel(f"{label}: convergence", "cycle", "value / tolerance", crit, log=True, hline=1.0))
    ts = [(c["cycle"], c["ts_eigenvalue"]) for c in opt["cycles"] if c["ts_eigenvalue"] is not None]
    if ts:
        panels.append(_panel(f"{label}: TS-mode Hessian eigenvalue", "cycle", "eigenvalue (a.u.)",
                             [("TS mode", [t[0] for t in ts], [t[1] for t in ts])], hline=0.0))
    return panels


def neb_panels(neb):
    """Panels for a NEB: the path profile and the force convergence."""
    panels = []
    prof = neb["profile"]
    if prof:
        label = "final" if prof["iteration"] is not None and prof["iteration"] < 0 else f"iteration {prof['iteration']}"
        panels.append(_panel(f"NEB path ({label}, {prof['source']})", "path distance (Bohr)",
                             "ΔE (kcal/mol)", [("path", prof["distance"], [e * HARTREE_TO_KCAL for e in prof["energy"]])]))
    elif neb["path"]:
        panels.append(_panel("NEB path", "path distance (Å)", "ΔE (kcal/mol)",
                             [("path", [p["distance"] for p in neb["path"]], [p["de_kcal"] for p in neb["path"]])]))
    it = neb["iterations"]
    if it:
        x = [r["iteration"] for r in it]
        traces = [("max|Fp|", x, [r["max_fp"] for r in it]), ("RMS(Fp)", x, [r["rms_fp"] for r in it])]
        ci = [r for r in it if r["max_fci"]]
        if ci:
            traces.append(("max|F(CI)|", [r["iteration"] for r in ci], [r["max_fci"] for r in ci]))
        panels.append(_panel("NEB convergence", "NEB iteration", "force (Eh/Bohr)", traces, log=True,
                             hline=neb["threshold_max_fp"]))
    return panels


def irc_panels(irc):
    """Panel for an IRC: energy along the path relative to the TS (or the start while running)."""
    if irc["path"]:
        ts = next((p["step"] for p in irc["path"] if p["ts"]), irc["path"][0]["step"])
        x = [p["step"] - ts for p in irc["path"]]
        y = [p["de_kcal"] for p in irc["path"]]
        ref = next(p["de_kcal"] for p in irc["path"] if p["step"] == ts)
        return [_panel("IRC path", "step (backward < 0 < forward)", "ΔE vs TS (kcal/mol)", [("IRC", x, [v - ref for v in y])])]
    points = [(-s["step"], s["energy"]) for s in reversed(irc["backward"])] + [(s["step"], s["energy"]) for s in irc["forward"]]
    if not points:
        return []
    points.sort()
    ref = min(points, key=lambda p: abs(p[0]))[1]
    return [_panel("IRC path (in progress)", "step (backward < 0 < forward)", "ΔE vs start (kcal/mol)",
                   [("IRC", [p[0] for p in points], _rel_kcal([p[1] for p in points], ref))])]


def scan_panels(scan):
    """Panel for a relaxed scan: relative energy against the scan coordinate (or step for 2D scans)."""
    one_d = len(scan["parameters"]) <= 1
    if scan["results"] and one_d:
        x, e = [r[0] for r in scan["results"]], [r[-1] for r in scan["results"]]
    else:
        done = [s for s in scan["steps"] if s["energy"] is not None]
        x = [s["coords"][0] if one_d and s["coords"] else s["step"] for s in done]
        e = [s["energy"] for s in done]
    if not e:
        return []
    xlabel = f"{scan['parameters'][0][0]} {scan['parameters'][0][1]}" if one_d and scan["parameters"] else "scan step"
    return [_panel("Relaxed surface scan", xlabel, "ΔE (kcal/mol)", [("scan", x, _rel_kcal(e, min(e)))])]


def panels_for(spec, data):
    """All panels for the job, in display order (first panel is the headline energy plot)."""
    st = data["stages"]
    panels = []
    if "neb" in st:
        panels += neb_panels(st["neb"])
    if "irc" in st:
        panels += irc_panels(st["irc"])
    if "scan" in st:
        panels += scan_panels(st["scan"])
    for key in ("opt", "optts"):
        if key in st:
            panels += opt_panels(st[key], "TS optimisation" if key == "optts" else "Optimisation")
    if spec["job_type"] == "sp":
        panels += cc_panels(data["cc"]) if data.get("cc") and data["cc"]["iterations"] else []
        panels += scf_panels(data)
    return panels


# ---- rendering ------------------------------------------------------------------------------------
def build_figure(spec, data, title=""):
    """A plotly figure with one row per panel, or ``None`` if there is nothing to plot."""
    from plotly.subplots import make_subplots

    panels = panels_for(spec, data)
    if not panels:
        return None
    fig = make_subplots(rows=len(panels), cols=1, subplot_titles=[p["title"] for p in panels],
                        vertical_spacing=0.25 / len(panels))
    for row, p in enumerate(panels, start=1):
        for name, x, y in p["traces"]:
            fig.add_scatter(x=x, y=y, name=name, mode="lines+markers", row=row, col=1,
                            showlegend=len(p["traces"]) > 1)
        if p["hline"] is not None:
            fig.add_hline(y=p["hline"], line_dash="dash", line_color="grey", row=row, col=1)
        fig.update_xaxes(title_text=p["xlabel"], row=row, col=1)
        fig.update_yaxes(title_text=p["ylabel"], type="log" if p["log"] else "linear", row=row, col=1)
    fig.update_layout(title=title, height=320 * len(panels) + 80, width=900, template="plotly_white")
    return fig


def export(fig, base, refresh=None):
    """Write ``base``.html/.png/.pdf; returns ``(written_paths, warnings)``.

    ``refresh`` (seconds) adds an auto-reload tag to the HTML for watch mode.
    """
    base = Path(base)
    html = fig.to_html(include_plotlyjs=True, full_html=True)
    if refresh:
        html = html.replace("<head>", f'<head><meta http-equiv="refresh" content="{int(refresh)}">', 1)
    base.with_suffix(".html").write_text(html)
    written, warnings = [base.with_suffix(".html")], []
    for ext in (".png", ".pdf"):
        try:
            fig.write_image(base.with_suffix(ext))
            written.append(base.with_suffix(ext))
        except Exception as exc:  # kaleido or Chrome missing (common on HPC nodes)
            warnings.append(f"Could not write {ext} ({type(exc).__name__}: {exc}). Install kaleido + Chrome.")
            break
    return written, warnings


def has_display():
    """True on macOS/Windows, or on Linux when ``DISPLAY`` or ``WAYLAND_DISPLAY`` is set."""
    return sys.platform in ("darwin", "win32") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def open_in_browser(html_path):
    """Open the HTML figure; returns False if no browser could be started."""
    try:
        return webbrowser.open(Path(html_path).resolve().as_uri())
    except webbrowser.Error:
        return False


def ascii_plot(x, y, width=64, height=14, title="", xlabel="", ylabel=""):
    """Dependency-free scatter plot of ``y`` against ``x`` as a string."""
    pts = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    if not pts:
        return ""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    xr, yr = (x1 - x0) or 1.0, (y1 - y0) or 1.0
    grid = [[" "] * width for _ in range(height)]
    for a, b in pts:
        col = round((a - x0) / xr * (width - 1))
        row = height - 1 - round((b - y0) / yr * (height - 1))
        grid[row][col] = "*"
    label_w = max(len(f"{y1:.4g}"), len(f"{y0:.4g}"))
    lines = [f"{title}  [{ylabel}]" if title else f"[{ylabel}]"]
    for i, row in enumerate(grid):
        label = f"{y1:.4g}" if i == 0 else f"{y0:.4g}" if i == height - 1 else ""
        lines.append(f"{label:>{label_w}} |" + "".join(row))
    lines.append(" " * label_w + " +" + "-" * width)
    lo, hi = f"{x0:.4g}", f"{x1:.4g}"
    lines.append(" " * (label_w + 2) + lo + f"{xlabel:^{width - len(lo) - len(hi)}}" + hi)
    return "\n".join(lines)


def ascii_figure(spec, data):
    """ASCII rendering of the headline panel (first trace of the first panel)."""
    panels = panels_for(spec, data)
    if not panels:
        return ""
    p = panels[0]
    name, x, y = p["traces"][0]
    return ascii_plot(x, y, title=p["title"], xlabel=p["xlabel"], ylabel=p["ylabel"])
