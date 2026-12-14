"""Shared version: all present sub-packages carry the same version and pin each other exactly to it."""
import tomllib
from pathlib import Path

PACKAGES = Path(__file__).parents[2]


def test_shared_version_and_pins() -> None:
    projects = [tomllib.loads(p.read_text())["project"] for p in sorted(PACKAGES.glob("*/pyproject.toml"))]
    versions = {p["name"]: p["version"] for p in projects}
    assert len(set(versions.values())) == 1, f"versions differ: {versions}"
    version = projects[0]["version"]
    deps = [(p["name"], d) for p in projects for d in p["dependencies"] + sum(p.get("optional-dependencies", {}).values(), [])]
    wrong = [(n, d) for n, d in deps if d.startswith("simsuite-") and not d.replace(" ", "").endswith(f"=={version}")]
    assert not wrong, f"pins do not match {version}: {wrong}"
