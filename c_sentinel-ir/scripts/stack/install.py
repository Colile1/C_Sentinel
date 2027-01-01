"""
install.py - the one-time setup: packages, and a deploy/.env with real secrets.

Author: Colile
"""

from __future__ import annotations

import secrets
import subprocess
import sys

from stack.shell import ENV_EXAMPLE, ENV_FILE, VENV_DIR, VENV_PYTHON, fail, run

_PLACEHOLDER = "CHANGE_ME"


def fill_secrets(example: str) -> str:
    """
    Purpose: turn the example environment file into one with real secrets.
    Inputs:  example - the text of deploy/.env.example.
    Output:  the same text with every CHANGE_ME value replaced by a random one.
             The signing key gets 32 bytes, which HS256 needs; the rest get 16.
    """
    lines = []
    for line in example.splitlines():
        name, separator, value = line.partition("=")
        if separator and not line.startswith("#") and value.startswith(_PLACEHOLDER):
            line = f"{name}={secrets.token_hex(32 if name == 'JWT_SECRET' else 16)}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def _venv_works() -> bool:
    """Purpose: whether .venv has a Python that starts; one copied from another
    machine does not. Inputs: none. Output: bool."""
    if not VENV_PYTHON.is_file():
        return False
    try:
        return run([str(VENV_PYTHON), "--version"], quiet=True) == 0
    except OSError:
        return False


def install_packages() -> None:
    """
    Purpose: create .venv if needed and install the pinned packages.
    Inputs:  none.
    Output:  None; stops with a message when a step fails.
    """
    if sys.version_info[:2] != (3, 11) and not _venv_works():
        fail(f"Python 3.11 is needed, this is {sys.version.split()[0]}.")
    if not _venv_works():
        print("Creating .venv")
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV_DIR)], check=True)
    pip = [str(VENV_PYTHON), "-m", "pip", "install", "--disable-pip-version-check"]
    print("Installing packages (several minutes the first time)")
    locks = ["-r", "requirements.lock.txt", "-r", "requirements-dev.lock.txt"]
    if run([*pip, *locks]) != 0 or run([*pip, "--no-deps", "-e", "."]) != 0:
        fail("a package did not install. Run setup again; it resumes where it stopped.")


def create_env_file() -> None:
    """Purpose: write deploy/.env once, never over an existing one.
    Inputs: none. Output: None."""
    if ENV_FILE.exists():
        print("deploy/.env: kept as it is")
        return
    ENV_FILE.write_text(
        fill_secrets(ENV_EXAMPLE.read_text(encoding="utf-8")), encoding="utf-8", newline="\n"
    )
    ENV_FILE.chmod(0o600)
    print("deploy/.env: created with random secrets")
