# Tests and coverage

[![tests](https://github.com/pcyra2/OrcaStatus/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/pcyra2/OrcaStatus/actions/workflows/tests.yml)
[![coverage](https://img.shields.io/endpoint?url=https://pcyra2.github.io/OrcaStatus/coverage-badge.json)](https://pcyra2.github.io/OrcaStatus/coverage/index.html)

The test suite runs on every push and pull request, on Python 3.10–3.13
([tests workflow](https://github.com/pcyra2/OrcaStatus/actions/workflows/tests.yml)). The tests parse
real ORCA 6.1 outputs in `tests/jobs/` (see {doc}`developer`). The docs build runs the tests again
with coverage, which produces the tables below.

Run them yourself with:

```bash
pip install -e .[test]
pytest --cov=orcastatus                 # summary in the terminal
make -C docs report html                # + this page and the HTML coverage report
```

```{include} _generated/test-report.md
```
