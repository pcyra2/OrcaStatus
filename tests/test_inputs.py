import pytest

from conftest import JOBS, load
from orcastatus.inputs import find_job_files, parse_input

EXPECTED = {
    "sp_dft": ("sp", ["sp"]),
    "sp_dlpno": ("sp", ["sp"]),
    "opt": ("opt", ["opt"]),
    "freq": ("opt", ["opt", "freq"]),
    "freq_only": ("freq", ["freq"]),
    "optts_freq": ("optts", ["optts", "freq"]),
    "neb_ci": ("neb", ["neb"]),
    "neb_ts": ("neb-ts", ["neb", "optts", "freq"]),
    "irc": ("irc", ["irc"]),
    "scan": ("scan", ["scan"]),
    "scants": ("scants", ["scan", "optts"]),
    "failed": ("optts", ["optts"]),
}


@pytest.mark.parametrize("case", sorted(EXPECTED))
def test_job_type_of_fixtures(case):
    spec = parse_input(find_job_files(JOBS / case)[0])
    assert (spec["job_type"], spec["stages"]) == EXPECTED[case]
    assert spec["nprocs"] == 4 and spec["maxcore"] == 1000
    assert (spec["charge"], spec["mult"]) == (0, 1)


def test_cc_flag():
    assert parse_input(JOBS / "sp_dlpno" / "sp.inp")["is_cc"]
    assert not parse_input(JOBS / "sp_dft" / "sp.inp")["is_cc"]


@pytest.mark.parametrize("text, job, stages", [
    ("! PBE def2-SVP ZOOM-NEB-TS\n* xyz 0 1\nH 0 0 0\n*", "neb-ts", ["neb", "optts"]),
    ("! XTB2 NEB-CI NumFreq\n* xyz 0 1\nH 0 0 0\n*", "neb", ["neb", "freq"]),
    ("! B3LYP def2-SVP TightOpt # comment OptTS\n* xyz 0 1\nH 0 0 0\n*", "opt", ["opt"]),
    ("! HF STO-3G\n%geom scan B 0 1 [1.0 1.1 1.2] end end\n* xyz 0 1\nH 0 0 0\n*", "scan", ["scan"]),
    ("! HF STO-3G AnFreq\n* xyz -1 2\nH 0 0 0\n*", "freq", ["freq"]),
])
def test_detect_from_snippets(tmp_path, text, job, stages):
    inp = tmp_path / "job.inp"
    inp.write_text(text)
    spec = parse_input(inp)
    assert (spec["job_type"], spec["stages"]) == (job, stages)


def test_scan_and_block_parsing(tmp_path):
    inp = tmp_path / "scan.inp"
    inp.write_text("! r2SCAN-3c Opt PAL8\n%maxcore 2000\n%geom\n MaxIter 200\n Scan\n"
                   "  B 0 1 = 1.0, 2.0, 11\n  A 2 0 1 = 100, 120, 3\n end\nend\n* xyzfile 1 2 mol.xyz\n")
    spec = parse_input(inp)
    assert spec["job_type"] == "scan" and spec["scan_total_steps"] == 33
    assert spec["scan"][0] == {"type": "B", "atoms": [0, 1], "start": 1.0, "end": 2.0, "steps": 11}
    assert (spec["nprocs"], spec["maxcore"], spec["geom_maxiter"]) == (8, 2000, 200)
    assert (spec["charge"], spec["mult"], spec["coord_file"]) == (1, 2, "mol.xyz")


def test_find_job_files_prefers_input_with_output_and_slurm_log(tmp_path):
    (tmp_path / "a.inp").write_text("! HF\n")
    (tmp_path / "constraints.inp").write_text("$constrain\n")
    inp, out = find_job_files(tmp_path)
    assert inp.name == "a.inp" and out is None
    (tmp_path / "slurm-1.out").write_text("   O   R   C   A   \nProgram Version 6.1.0\n")
    assert find_job_files(tmp_path)[1].name == "slurm-1.out"


def test_find_job_files_without_input(tmp_path):
    with pytest.raises(FileNotFoundError):
        find_job_files(tmp_path)
