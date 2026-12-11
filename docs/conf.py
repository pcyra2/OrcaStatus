"""Sphinx configuration for the OrcaStatus documentation.

Build from the repository root with

    sphinx-build -b html docs docs/_build/html
"""
import os
import sys

# Import the package from this checkout, even when it is not installed.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
# Local extensions (the test/coverage report).
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "_ext")))

from orcastatus import __version__ as release  # noqa: E402

# -- Project information ---------------------------------------------------------------------
project = "OrcaStatus"
author = "Ross Amory"
copyright = "2026, " + author
version = release

# -- General configuration -------------------------------------------------------------------
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "myst_parser",
    "sphinxarg.ext",
    "sphinxcontrib.mermaid",
    "test_report",
]

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
root_doc = "index"
templates_path = ["_templates"]
# _generated holds the test/coverage results; test-report.md is pulled in by testing.md.
exclude_patterns = ["_build", "_generated", "_ext", "Thumbs.db", ".DS_Store"]

myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3

intersphinx_mapping = {"python": ("https://docs.python.org/3", None)}

# Flowcharts (how-it-works.md): natural height instead of a fixed 500px box, which shrinks tall charts.
mermaid_height = "auto"

# -- autodoc / autosummary -------------------------------------------------------------------
autosummary_generate = True
autosummary_imported_members = False
autodoc_default_options = {
    "members": True,
    "undoc-members": True,
    "member-order": "bysource",
}
autodoc_typehints = "signature"
# kaleido is only needed for PNG/PDF export, so the docs build should not require it.
autodoc_mock_imports = ["kaleido"]

# -- HTML ------------------------------------------------------------------------------------
html_theme = "furo"
html_title = f"OrcaStatus {release}"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_theme_options = {
    "source_repository": "https://github.com/pcyra2/OrcaStatus/",
    "source_branch": "main",
    "source_directory": "docs/",
}
