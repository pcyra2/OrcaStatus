import os
import shutil
import time
from pathlib import Path

import pytest

from orcastatus import find_job_files, parse_input, parse_output

JOBS = Path(__file__).parent / "jobs"
CASES = sorted(p.name for p in JOBS.iterdir() if p.is_dir())


def load(case):
    """Parse a fixture job: returns (inp, out, spec, data)."""
    inp, out = find_job_files(JOBS / case)
    spec = parse_input(inp)
    return inp, out, spec, parse_output(out.read_text(), spec, out)


def truncated_copy(case, dest, fraction=0.5, age_s=0):
    """Copy a fixture job into ``dest`` with its output cut at ``fraction`` of the lines,
    simulating a job that is still running (age_s=0) or was killed (large age_s)."""
    src_inp, src_out = find_job_files(JOBS / case)
    for f in (JOBS / case).iterdir():
        if f.suffix in (".inp", ".xyz", ".interp"):
            shutil.copy(f, dest / f.name)
    lines = src_out.read_text().splitlines(keepends=True)
    out = dest / src_out.name
    out.write_text("".join(lines[: int(len(lines) * fraction)]))
    stamp = time.time() - age_s
    os.utime(out, (stamp, stamp))
    return dest / src_inp.name, out


@pytest.fixture
def jobs_dir():
    return JOBS
