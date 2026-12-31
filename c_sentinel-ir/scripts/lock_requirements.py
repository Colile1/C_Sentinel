"""
lock_requirements.py - write the two lock files from what is installed.

requirements.txt and requirements-dev.txt name the direct dependencies. This
follows them through the installed packages' own metadata and pins everything
they need, so test tools never end up in the runtime lock and a package nobody
asked for never ends up in either.

    python scripts/lock_requirements.py

Author: Colile
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_HEADER = (
    "# Sentinel-IR - exact versions, written by scripts/lock_requirements.py.\n"
    "# Do not edit by hand: change {source}, install, and run the script.\n"
)


def read_requirements(path: Path) -> list[Requirement]:
    """Purpose: the requirements a file names. Inputs: path.
    Output: one `Requirement` per line that is not blank or a comment."""
    lines = (line.split("#")[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [Requirement(line) for line in lines if line]


def closure(roots: list[Requirement]) -> dict[str, str]:
    """
    Purpose: every installed package the roots need, directly or not.
    Inputs:  roots - the direct requirements.
    Output:  {package name: version}.
    Raises:  `SystemExit` naming a direct requirement that is not installed.
    """
    pins: dict[str, str] = {}
    seen: set[tuple[str, frozenset[str]]] = set()
    queue = [(root, True) for root in roots]
    while queue:
        requirement, is_root = queue.pop()
        key = (canonicalize_name(requirement.name), frozenset(requirement.extras))
        if key in seen:
            continue
        seen.add(key)
        try:
            package = distribution(requirement.name)
        except PackageNotFoundError:
            if is_root:
                raise SystemExit(f"Not installed: {requirement.name}. Install it first.") from None
            continue  # wanted on another platform only, e.g. uvloop on Linux
        pins[package.metadata["Name"]] = package.version
        for line in package.requires or []:
            child = Requirement(line)
            extras = requirement.extras or {""}
            if child.marker is None or any(child.marker.evaluate({"extra": e}) for e in extras):
                queue.append((child, False))
    return pins


def write_lock(pins: dict[str, str], source: str, target: str) -> None:
    """Purpose: write one lock file. Inputs: the pins, the file they came from,
    the file to write. Output: None."""
    lines = [f"{name}=={pins[name]}" for name in sorted(pins, key=str.lower)]
    text = _HEADER.format(source=source) + "\n" + "\n".join(lines) + "\n"
    (PROJECT_ROOT / target).write_text(text, encoding="utf-8", newline="\n")
    print(f"{target}: {len(pins)} packages")


def main() -> int:
    """Purpose: write both locks. Inputs: none. Output: 0."""
    runtime = closure(read_requirements(PROJECT_ROOT / "requirements.txt"))
    dev = closure(read_requirements(PROJECT_ROOT / "requirements-dev.txt"))
    # pip itself is a dependency of pip-audit, but pinning it would make every
    # install replace the pip that is running it.
    only_dev = {n: version for n, version in dev.items() if n not in runtime and n != "pip"}
    write_lock(runtime, "requirements.txt", "requirements.lock.txt")
    write_lock(only_dev, "requirements-dev.txt", "requirements-dev.lock.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
