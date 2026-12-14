"""Sphinx configuration: MyST Markdown, pydata theme, API from docstrings."""
import importlib.metadata

project = "SimSuite"
release = importlib.metadata.version("simsuite-core")
version = release

extensions = [
    "myst_parser",
    "sphinx_design",
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
]
myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3
myst_fence_as_directive = ["mermaid"]

exclude_patterns = ["_build", "requirements.txt"]

autodoc_default_options = {"members": True, "undoc-members": True, "show-inheritance": True}
autodoc_member_order = "bysource"
autodoc_typehints = "signature"
autodoc_mock_imports = ["lammps", "openff", "fairchem", "deepmd", "torch"]

html_theme = "pydata_sphinx_theme"
html_title = "SimSuite"
html_theme_options = {
    "navigation_with_keys": False,
    "show_toc_level": 2,
}
