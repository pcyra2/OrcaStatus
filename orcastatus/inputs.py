"""Locate the ORCA input/output files of a job and parse the input file."""
import re
from pathlib import Path

from .textparse import NUM, find_last

#: ``!`` keywords that request a geometry optimisation.
OPT_KEYWORDS = {"OPT", "COPT", "ZOPT", "GDIISOPT", "LOOSEOPT", "NORMALOPT",
                "TIGHTOPT", "VERYTIGHTOPT", "SLOPPYOPT"}
#: ``!`` keywords that request a frequency calculation (adds a trailing ``"freq"`` stage).
FREQ_KEYWORDS = {"FREQ", "NUMFREQ", "ANFREQ"}
#: Keywords matching this pattern mark a correlated (MP2/CC) job: ``spec["is_cc"]``.
CC_PATTERN = re.compile(r"MP2|MP3|CCSD|QCISD|CEPA|CISD|DLPNO")


def is_orca_output(path):
    """True if ``path`` looks like an ORCA output file (banner in the first lines)."""
    try:
        with open(path, errors="replace") as fh:
            head = fh.read(20000)
    except OSError:
        return False
    return "O   R   C   A" in head or ("Program Version" in head and "ORCA" in head)


def find_job_files(directory=".", inp=None, out=None):
    """Return ``(input_path, output_path)`` for the ORCA job in ``directory``.

    Without overrides the input with a sibling ``.out`` that changed most
    recently wins; the output is the same-stem ``.out`` or, failing that, the
    newest ``*.out``/``*.log`` file carrying the ORCA banner (e.g. SLURM logs).
    """
    directory = Path(directory)
    if inp is None:
        inputs = sorted(directory.glob("*.inp"), key=lambda p: p.stat().st_mtime)
        inputs = [p for p in inputs if _is_job_input(p)]
        if not inputs:
            raise FileNotFoundError(f"No ORCA input (*.inp) found in {directory}")
        with_out = [p for p in inputs if p.with_suffix(".out").exists()]
        candidates = with_out or inputs
        inp = max(candidates, key=lambda p: p.with_suffix(".out").stat().st_mtime
                  if p.with_suffix(".out").exists() else p.stat().st_mtime)
    inp = Path(inp)
    if out is None:
        out = inp.with_suffix(".out")
        if not out.exists():
            logs = [p for ext in ("*.out", "*.log") for p in directory.glob(ext)]
            logs = sorted((p for p in logs if is_orca_output(p)),
                          key=lambda p: p.stat().st_mtime)
            out = logs[-1] if logs else None
    return inp, (Path(out) if out else None)


def _is_job_input(path):
    """Skip helper files such as xtb ``$constrain`` inputs: a job input has a ``!`` line."""
    try:
        return any(line.lstrip().startswith("!") for line in path.read_text(errors="replace").splitlines())
    except OSError:
        return False


def _blocks(text):
    """Return ``{name: body}`` for every ``%name ...`` block (body runs to the next %, * or !)."""
    blocks = {}
    for m in re.finditer(r"^\s*%(\w+)(.*?)(?=^\s*[%*!]|\Z)", text, re.MULTILINE | re.DOTALL):
        blocks[m.group(1).lower()] = blocks.get(m.group(1).lower(), "") + m.group(2)
    return blocks


def _scan_coordinates(geom):
    """Parse ``Scan`` lines of a %geom block: ``B 0 1 = 1.0, 2.0, 10`` or ``B 0 1 [1.0 1.1]``."""
    coords = []
    body = re.search(r"\bscan\b(.*?)\bend\b", geom, re.IGNORECASE | re.DOTALL)
    if not body:
        return coords
    for line in body.group(1).splitlines():
        m = re.match(rf"\s*([BADT])\s+([\d\s]+?)\s*=\s*({NUM})\s*,\s*({NUM})\s*,\s*(\d+)", line, re.I)
        if m:
            coords.append({"type": m.group(1).upper(), "atoms": [int(a) for a in m.group(2).split()],
                           "start": float(m.group(3)), "end": float(m.group(4)), "steps": int(m.group(5))})
            continue
        m = re.match(r"\s*([BADT])\s+([\d\s]+?)\s*\[(.*)\]", line, re.I)
        if m:
            values = [float(v) for v in m.group(3).replace(",", " ").split()]
            coords.append({"type": m.group(1).upper(), "atoms": [int(a) for a in m.group(2).split()],
                           "start": values[0], "end": values[-1], "steps": len(values)})
    return coords


def detect_job_type(keywords, blocks):
    """Return ``(job_type, stages)`` from the ``!`` keywords and % blocks.

    Precedence: NEB > IRC > ScanTS > Scan > OptTS > Opt > Freq > SP.
    """
    freq = bool(keywords & FREQ_KEYWORDS)
    scan = bool(_scan_coordinates(blocks.get("geom", "")))
    neb = [k for k in keywords if "NEB" in k]
    if neb:
        ts = any(k.endswith("-TS") for k in neb)
        job, stages = ("neb-ts", ["neb", "optts"]) if ts else ("neb", ["neb"])
    elif "IRC" in keywords:
        job, stages = "irc", ["irc"]
    elif "SCANTS" in keywords:
        job, stages = "scants", ["scan", "optts"]
    elif scan:
        job, stages = "scan", ["scan"]
    elif "OPTTS" in keywords:
        job, stages = "optts", ["optts"]
    elif keywords & OPT_KEYWORDS:
        job, stages = "opt", ["opt"]
    elif freq:
        return "freq", ["freq"]
    else:
        job, stages = "sp", ["sp"]
    return job, stages + (["freq"] if freq else [])


def parse_input(path):
    """Parse an ORCA input file into a plain ``spec`` dict."""
    raw = Path(path).read_text(errors="replace")
    text = re.sub(r"#.*", "", raw)  # strip comments
    bang = [l.strip()[1:].strip() for l in text.splitlines() if l.strip().startswith("!")]
    keywords = {k.upper() for line in bang for k in line.split()}
    blocks = _blocks(text)
    job_type, stages = detect_job_type(keywords, blocks)
    coord = re.search(r"^\s*\*\s*(\w+)\s+(-?\d+)\s+(\d+)\s*(\S*)", text, re.MULTILINE)

    nprocs = find_last(r"nprocs\s+(\d+)", blocks.get("pal", ""), int, flags=re.I)
    if nprocs is None:
        nprocs = next((int(k[3:]) for k in keywords if re.fullmatch(r"PAL\d+", k)), 1)
    geom, neb, irc = blocks.get("geom", ""), blocks.get("neb", ""), blocks.get("irc", "")
    scan = _scan_coordinates(geom)
    return {
        "input": str(path),
        "method": " ".join(bang),
        "keywords": sorted(keywords),
        "job_type": job_type,
        "stages": stages,
        "is_cc": any(CC_PATTERN.search(k) for k in keywords),
        "nprocs": nprocs,
        "maxcore": find_last(r"(\d+)", blocks.get("maxcore", ""), int),
        "charge": int(coord.group(2)) if coord else None,
        "mult": int(coord.group(3)) if coord else None,
        "coord_file": coord.group(4) if coord and coord.group(4) else None,
        "geom_maxiter": find_last(r"maxiter\s+(\d+)", geom, int, flags=re.I),
        "scan": scan,
        "scan_total_steps": _product(c["steps"] for c in scan) if scan else None,
        "neb_images": find_last(r"nimages\s+(\d+)", neb, int, flags=re.I),
        "irc_maxiter": find_last(r"maxiter\s+(\d+)", irc, int, flags=re.I),
    }


def _product(values):
    total = 1
    for v in values:
        total *= v
    return total
